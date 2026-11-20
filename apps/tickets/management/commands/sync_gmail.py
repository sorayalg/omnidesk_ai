import time
from django.core.management.base import BaseCommand
from django.conf import settings
from apps.tickets.models import GmailMailbox
from apps.tickets.services import sync_mailbox
from apps.subscriptions.models import Subscription


class Command(BaseCommand):
    help = "Import new Gmail messages into the shared organization inbox."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")

    def handle(self, *args, **options):
        while True:
            eligible = GmailMailbox.objects.filter(is_active=True, organization__is_active=True,
                organization_id__in=Subscription.objects.valid().values("organization_id"))
            for pk in eligible.values_list("pk", flat=True):
                try:
                    sync_mailbox(pk)
                except Exception:
                    GmailMailbox.objects.filter(pk=pk, is_active=True).update(sync_error="sync_failed")
                    self.stderr.write(f"Mailbox {pk}: sync failed; check connection and Google access.")
            if not options["loop"]:
                return
            time.sleep(settings.GMAIL_SYNC_INTERVAL)
