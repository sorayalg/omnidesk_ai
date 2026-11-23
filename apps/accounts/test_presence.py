from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from redis import RedisError
from rest_framework.test import APIClient

from apps.organizations.models import Organization
from apps.subscriptions.models import Subscription
from . import presence
from .models import CustomUser


class PresenceSetup:
    def setUp(self):
        self.organization = Organization.objects.create(name="Alpha", is_active=True)
        self.admin = self.member("admin@example.com", role="admin")
        self.subscription = Subscription.objects.create(
            organization=self.organization, starts_at=timezone.now() - timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=30),
        )
        self.url = reverse("accounts:presence")
        self.client = APIClient()
        self.client.force_login(self.admin)

    def member(self, email, **changes):
        return CustomUser.objects.create_user(email, **{
            "organization": self.organization, "role": "agent", "is_active": True,
            "email_verified_at": timezone.now(), **changes,
        })


class PresenceAPITests(PresenceSetup, TestCase):
    def test_csrf_and_session_identity_are_required(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.admin)
        with patch("apps.accounts.views.heartbeat", return_value=True) as beat:
            self.assertEqual(client.post(self.url, {}, format="json").status_code, 403)
            token = client.get(reverse("accounts:csrf")).data["csrf_token"]
            for payload in ({"user_id": self.admin.pk + 1}, {"organization_id": 99}, {"online": True}, {"device": "mobile"}):
                self.assertEqual(client.post(self.url, payload, format="json", HTTP_X_CSRFTOKEN=token).status_code, 400)
            beat.assert_not_called()
            response = client.post(self.url, {}, format="json", HTTP_X_CSRFTOKEN=token)
            self.assertEqual(response.status_code, 204)
            self.assertEqual(response["Cache-Control"], "no-store")
            beat.assert_called_once()
            self.assertEqual(beat.call_args.args[0].pk, self.admin.pk)
            self.assertEqual(beat.call_args.args[1], client.session.session_key)

    def test_admin_manager_and_agent_can_only_report_their_own_presence(self):
        with patch("apps.accounts.views.heartbeat", return_value=True) as beat:
            for role in CustomUser.Role.values:
                user = self.member(f"{role}@alpha.example", role=role)
                client = APIClient()
                client.force_login(user)
                self.assertEqual(client.post(self.url, {}, format="json").status_code, 204)
                self.assertEqual(beat.call_args.args[0].pk, user.pk)

    def test_anonymous_internal_and_ineligible_accounts_are_denied(self):
        internal = CustomUser.objects.create_superuser("internal@example.com", "Strong-pass-927!")
        inactive = self.member("inactive@example.com", is_active=False)
        unverified = self.member("unverified@example.com", is_active=False, email_verified_at=None)
        with patch("apps.accounts.views.heartbeat", return_value=True) as beat:
            for user in (None, internal, inactive, unverified):
                client = APIClient()
                if user:
                    client.force_login(user)
                self.assertEqual(client.post(self.url, {}, format="json").status_code, 403)
            self.organization.is_active = False
            self.organization.save()
            self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 403)
            self.organization.is_active = True
            self.organization.save()
            self.subscription.status = "canceled"
            self.subscription.save()
            self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 403)
            beat.assert_not_called()

    def test_heartbeat_get_is_not_a_mutation(self):
        with patch("apps.accounts.views.heartbeat") as beat:
            self.assertEqual(self.client.get(self.url).status_code, 405)
            beat.assert_not_called()

    def test_device_hint_is_derived_from_request_headers(self):
        with patch("apps.accounts.views.heartbeat", return_value=True) as beat:
            response = self.client.post(self.url, {}, format="json", HTTP_USER_AGENT="Mozilla/5.0 (iPhone) Mobile Safari/604.1")
            self.assertEqual(response.status_code, 204)
            self.assertEqual(beat.call_args.args[2], "mobile")

    def test_store_outage_does_not_break_members_or_logout(self):
        inactive = self.member("inactive@example.com", is_active=False)
        with patch("apps.accounts.presence.client", side_effect=RedisError("private connection details")):
            with self.assertLogs("apps.accounts.presence", level="WARNING"):
                response = self.client.post(self.url, {}, format="json")
                self.assertEqual(response.status_code, 503)
                self.assertNotIn("private", str(response.data))
                listing = self.client.get(reverse("accounts:members"))
                self.assertEqual(listing.status_code, 200)
                states = {row["id"]: row["presence"] for row in listing.data["results"]}
                self.assertEqual(states[self.admin.pk], "unknown")
                self.assertEqual(states[inactive.pk], "offline")
                self.assertTrue(all(row["devices"] == [] for row in listing.data["results"]))
                self.assertEqual(self.client.post(reverse("accounts:logout"), {}, format="json").status_code, 204)
            self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 403)


class PresenceRedisTests(PresenceSetup, TestCase):
    """Real Redis tests run in Compose; local browser checks do not require Redis."""

    def setUp(self):
        self.redis = presence.client()
        try:
            self.redis.ping()
        except RedisError:
            self.skipTest("Redis integration checks require the Compose environment.")
        prefix = "test-presence:" + uuid4().hex
        override = override_settings(PRESENCE_KEY_PREFIX=prefix)
        override.enable()
        self.addCleanup(override.disable)

        def clean_keys():
            keys = list(self.redis.scan_iter(match=prefix + ":*"))
            if keys:
                self.redis.delete(*keys)

        self.addCleanup(clean_keys)
        super().setUp()

    def states(self):
        response = self.client.get(reverse("accounts:members"))
        self.assertEqual(response.status_code, 200)
        return {row["id"]: row["presence"] for row in response.data["results"]}

    def test_heartbeat_expires_and_does_not_change_last_login(self):
        self.assertEqual(self.states()[self.admin.pk], "offline")
        before = CustomUser.objects.get(pk=self.admin.pk).last_login
        self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 204)
        self.assertEqual(self.states()[self.admin.pk], "online")
        self.assertEqual(CustomUser.objects.get(pk=self.admin.pk).last_login, before)
        key = presence.presence_key(self.organization.pk, self.admin.pk)
        self.assertGreater(self.redis.ttl(key), 0)
        self.assertLessEqual(self.redis.ttl(key), 90)
        fingerprint = presence.session_fingerprint(self.client.session.session_key)
        self.assertNotEqual(fingerprint, self.client.session.session_key)
        entry = fingerprint + ":unknown"
        self.assertEqual(self.redis.zrange(key, 0, -1), [entry])
        server_seconds, _ = self.redis.time()
        self.redis.zadd(key, {entry: server_seconds - 1})
        self.assertEqual(self.states()[self.admin.pk], "offline")
        self.client.post(self.url, {}, format="json")
        self.assertEqual(self.states()[self.admin.pk], "online")
        self.assertEqual(self.redis.zcard(key), 1)
        self.redis.expire(key, 0)
        self.assertEqual(self.states()[self.admin.pk], "offline")

    def test_logout_only_removes_current_device(self):
        other_device = APIClient()
        other_device.force_login(self.admin)
        self.client.post(self.url, {}, format="json")
        other_device.post(self.url, {}, format="json")
        key = presence.presence_key(self.organization.pk, self.admin.pk)
        self.assertEqual(self.redis.zcard(key), 2)
        self.assertEqual(other_device.post(reverse("accounts:logout"), {}, format="json").status_code, 204)
        self.assertEqual(self.states()[self.admin.pk], "online")
        self.assertEqual(self.redis.zcard(key), 1)
        self.assertEqual(self.client.post(reverse("accounts:logout"), {}, format="json").status_code, 204)
        self.assertFalse(self.redis.exists(key))

    def test_tenant_namespaces_and_disabled_users_cannot_report_online(self):
        key = presence.presence_key(self.organization.pk + 100, self.admin.pk)
        self.redis.eval(presence.HEARTBEAT_SCRIPT, 1, key, "different-tenant-session", 90)
        self.assertEqual(self.states()[self.admin.pk], "offline")
        inactive = self.member("inactive@example.com", is_active=False)
        presence.heartbeat(inactive, "stale-session")
        self.assertEqual(self.states()[inactive.pk], "offline")

    def test_reading_directory_does_not_refresh_presence(self):
        self.client.post(self.url, {}, format="json")
        key = presence.presence_key(self.organization.pk, self.admin.pk)
        scores = self.redis.zrange(key, 0, -1, withscores=True)
        self.states()
        self.assertEqual(self.redis.zrange(key, 0, -1, withscores=True), scores)

    def test_online_devices_are_distinct_and_follow_logout(self):
        mobile = APIClient()
        mobile.force_login(self.admin)
        second_mobile = APIClient()
        second_mobile.force_login(self.admin)
        desktop_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140.0"
        mobile_agent = "Mozilla/5.0 (iPhone) Mobile Safari/604.1"
        self.client.post(self.url, {}, format="json", HTTP_USER_AGENT=desktop_agent)
        mobile.post(self.url, {}, format="json", HTTP_USER_AGENT=mobile_agent)
        second_mobile.post(self.url, {}, format="json", HTTP_USER_AGENT=mobile_agent)
        def record():
            return self.client.get(reverse("accounts:members")).data["results"][0]
        row = record()
        self.assertEqual(row["devices"], ["desktop", "mobile"])
        self.assertEqual(row["presence"], "online")
        self.assertNotIn(self.client.session.session_key, str(row))
        self.assertNotIn(presence.session_fingerprint(self.client.session.session_key), str(row))
        self.assertNotIn(desktop_agent, str(row))
        mobile.post(reverse("accounts:logout"), {}, format="json")
        self.assertEqual(record()["devices"], ["desktop", "mobile"])
        second_mobile.post(reverse("accounts:logout"), {}, format="json")
        self.assertEqual(record()["devices"], ["desktop"])

    def test_changed_hint_replaces_session_and_expired_device_is_hidden(self):
        key = presence.presence_key(self.organization.pk, self.admin.pk)
        session = self.client.session.session_key
        presence.heartbeat(self.admin, session, "desktop")
        presence.heartbeat(self.admin, session, "tablet")
        self.assertEqual(self.redis.zcard(key), 1)
        self.assertEqual(self.client.get(reverse("accounts:members")).data["results"][0]["devices"], ["tablet"])
        presence.heartbeat(self.admin, "another-session", "mobile")
        seconds, _ = self.redis.time()
        self.redis.zadd(key, {presence.session_fingerprint("another-session") + ":mobile": seconds - 1})
        row = self.client.get(reverse("accounts:members")).data["results"][0]
        self.assertEqual(row["devices"], ["tablet"])
        self.redis.expire(key, 0)
        row = self.client.get(reverse("accounts:members")).data["results"][0]
        self.assertEqual(row["presence"], "offline")
        self.assertEqual(row["devices"], [])

    def test_legacy_presence_entries_remain_online_until_next_heartbeat(self):
        key = presence.presence_key(self.organization.pk, self.admin.pk)
        fingerprint = presence.session_fingerprint(self.client.session.session_key)
        seconds, _ = self.redis.time()
        self.redis.zadd(key, {fingerprint: seconds + 90})
        self.redis.expire(key, 90)
        row = self.client.get(reverse("accounts:members")).data["results"][0]
        self.assertEqual(row["presence"], "online")
        self.assertEqual(row["devices"], ["unknown"])
        presence.heartbeat(self.admin, self.client.session.session_key, "desktop")
        self.assertEqual(self.redis.zcard(key), 1)
        self.assertEqual(self.client.get(reverse("accounts:members")).data["results"][0]["devices"], ["desktop"])

    def test_reactivated_account_cannot_inherit_old_presence(self):
        from .member_services import update_member
        member = self.member("member@example.com")
        presence.heartbeat(member, "old-session", "desktop")
        old_key = presence.presence_key(self.organization.pk, member.pk)
        update_member(actor=self.admin, member_id=member.pk, is_active=False)
        member = update_member(actor=self.admin, member_id=member.pk, is_active=True)
        # TestCase defers on_commit cleanup: the old Redis record still exists.
        self.assertTrue(self.redis.exists(old_key))
        row = next(row for row in self.client.get(reverse("accounts:members")).data["results"] if row["id"] == member.pk)
        self.assertEqual(row["presence"], "offline")
        self.assertEqual(row["devices"], [])
        presence.heartbeat(member, "new-session", "mobile")
        row = next(row for row in self.client.get(reverse("accounts:members")).data["results"] if row["id"] == member.pk)
        self.assertEqual(row["devices"], ["mobile"])
