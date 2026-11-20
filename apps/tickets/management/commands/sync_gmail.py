import time
from django.core.management.base import BaseCommand
from django.conf import settings
from apps.tickets.models import GmailMailbox
from apps.tickets.sync_health import run_sync
from django.db import close_old_connections, DatabaseError
from apps.subscriptions.models import Subscription


class Command(BaseCommand):
    help = "Import new Gmail messages into the shared organization inbox."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")

    def handle(self, *args, **options):
        while True:
            close_old_connections()
            try:
                eligible = GmailMailbox.objects.filter(is_active=True, organization__is_active=True,
                    organization_id__in=Subscription.objects.valid().values("organization_id"))
                for pk in list(eligible.values_list("pk", flat=True)):
                    result = run_sync(pk)
                    if result not in (None, "ok"):
                        self.stderr.write(f"Mailbox {pk}: {result}; retry scheduled.")
            except DatabaseError:
                # Never log raw database/credential errors or exit the polling loop.
                self.stderr.write("Gmail worker: database unavailable; retrying.")
                close_old_connections()
            if not options["loop"]:
                return
            time.sleep(settings.GMAIL_SYNC_INTERVAL)
