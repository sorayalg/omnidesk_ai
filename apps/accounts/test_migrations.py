from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class AccountTypeMigrationTests(TransactionTestCase):
    def test_existing_accounts_are_separated_without_changing_credentials(self):
        before = ("accounts", "0001_initial")
        after = ("accounts", "0002_email_auth_and_account_types")
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        try:
            executor.migrate([before])
            old_apps = executor.loader.project_state([
                before, ("organizations", "0002_organization_organizations_name_not_empty"),
            ]).apps
            OldUser = old_apps.get_model("accounts", "CustomUser")
            OldOrganization = old_apps.get_model("organizations", "Organization")
            customer_org = OldOrganization.objects.create(name="Customer company")
            user = OldUser.objects.create(
                username="existing", email="existing@example.com", password="preserved-password-hash",
                is_staff=True, is_superuser=True, is_active=True,
            )
            executor = MigrationExecutor(connection)
            executor.migrate([after])
            new_apps = executor.loader.project_state([after]).apps
            migrated = new_apps.get_model("accounts", "CustomUser").objects.get(pk=user.pk)
            self.assertIsNone(migrated.organization_id)
            self.assertEqual(migrated.account_type, "internal")
            self.assertEqual(migrated.password, "preserved-password-hash")
            self.assertEqual(migrated.email, "existing@example.com")
            self.assertTrue(migrated.is_active)
            self.assertTrue(migrated.is_superuser)
            self.assertTrue(new_apps.get_model("organizations", "Organization").objects.filter(pk=customer_org.pk).exists())
            self.assertFalse(new_apps.get_model("organizations", "Organization").objects.exclude(pk=customer_org.pk).exists())
        finally:
            MigrationExecutor(connection).migrate(latest)
