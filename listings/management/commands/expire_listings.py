import logging
import time

from analytics.services import send_deadline_reminders
from django.core.management.base import BaseCommand
from django.db import DatabaseError, close_old_connections
from django.utils import timezone

from listings.services import expire_overdue_listings


logger = logging.getLogger(__name__)


class Command(BaseCommand):

    help = "Automatically expire overdue food listings and reservations."

    def add_arguments(self, parser):
        parser.add_argument(
            "--watch",
            action="store_true",
            help="Run automatically every 60 seconds.",
        )

    def run_expiry(self):
        result = expire_overdue_listings()

        reminders_sent = send_deadline_reminders()

        timestamp = timezone.localtime().strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"[{timestamp}] "
                f"Expired listings: "
                f"{result['expired_listings']} | "
                f"Expired reservations: "
                f"{result['expired_reservations']} | "
                f"Reminders sent: {reminders_sent}"
            )
        )

    def handle(self, *args, **options):
        if not options["watch"]:
            self.run_expiry()
            return

        self.stdout.write(
            self.style.SUCCESS(
                "FoodLoop expiry scheduler started."
            )
        )

        self.stdout.write(
            "Running every 60 seconds. "
            "Press Ctrl+C to stop."
        )

        try:
            while True:
                close_old_connections()

                try:
                    self.run_expiry()

                except DatabaseError:
                    logger.exception(
                        "Expiry cycle failed."
                    )

                    self.stderr.write(
                        "Database error. "
                        "Retrying on the next cycle."
                    )

                finally:
                    close_old_connections()

                time.sleep(60)

        except KeyboardInterrupt:
            self.stdout.write(
                self.style.WARNING(
                    "Expiry scheduler stopped."
                )
            )
