from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from accounts.models import User, FoodProviderProfile
from analytics.models import ProviderPointLog
from listings.models import FoodListing
from reservations.models import Reservation


DEMO_PROVIDER_EMAIL = "foodloop-demo-provider@example.invalid"
DEMO_STUDENT_EMAIL = "foodloop-demo-student@example.invalid"

DEMO_PROVIDER_NAME = "[DEMO] Campus Food Provider"
DEMO_STUDENT_NAME = "[DEMO] Student"


class Command(BaseCommand):

    help = (
        "Generate four weeks of synthetic historical "
        "FoodLoop demonstration data."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--admin-email",
            required=True,
            help="Email of an existing active administrator.",
        )

        parser.add_argument(
            "--confirm-demo",
            action="store_true",
            help="Confirm that synthetic demo data may be created.",
        )

    def get_demo_user(self, email, full_name, role):
        user = User.objects.filter(
            email__iexact=email
        ).first()

        if user is not None:

            if (
                user.full_name != full_name
                or user.role != role
                or user.has_usable_password()
                or user.is_superuser
                or user.is_staff
                or user.account_status
                != User.AccountStatus.ACTIVE
            ):
                raise CommandError(
                    f"Demo account conflict: {email}"
                )

            return user

        return User.objects.create_user(
            email=email,
            full_name=full_name,
            password=None,
            role=role,
            account_status=User.AccountStatus.ACTIVE,
        )

    @transaction.atomic
    def handle(self, *args, **options):

        if not settings.DEBUG:
            raise CommandError(
                "Demo data generation is restricted "
                "to development environments."
            )

        if not options["confirm_demo"]:
            raise CommandError(
                "Use --confirm-demo to confirm "
                "synthetic data generation."
            )

        admin = User.objects.filter(
            email__iexact=options["admin_email"],
            role=User.Role.ADMIN,
            account_status=User.AccountStatus.ACTIVE,
            is_active=True,
        ).first()

        if admin is None:
            raise CommandError(
                "An active administrator account is required."
            )

        provider_user = self.get_demo_user(
            DEMO_PROVIDER_EMAIL,
            DEMO_PROVIDER_NAME,
            User.Role.PROVIDER,
        )

        student = self.get_demo_user(
            DEMO_STUDENT_EMAIL,
            DEMO_STUDENT_NAME,
            User.Role.STUDENT_STAFF,
        )

        provider, created = (
            FoodProviderProfile.objects.get_or_create(
                user=provider_user,
                defaults={
                    "organization_name": DEMO_PROVIDER_NAME,
                    "provider_type": "CAFETERIA",
                    "campus_location": "[DEMO] Campus",
                    "approved_by": admin,
                    "approved_at": timezone.now(),
                },
            )
        )

        if (
            provider.organization_name != DEMO_PROVIDER_NAME
            or provider.approved_at is None
        ):
            raise CommandError(
                "Demo provider profile conflict."
            )

        today = timezone.localdate()

        current_monday = today - timedelta(
            days=today.weekday()
        )

        history_start = current_monday - timedelta(
            weeks=4
        )

        categories = list(
            FoodListing.DietaryCategory.choices
        )

        listings_created = 0
        reservations_created = 0
        points_created = 0
        listings_skipped = 0

        for day_offset in range(28):

            day = history_start + timedelta(
                days=day_offset
            )

            deadline = timezone.make_aware(
                datetime.combine(
                    day,
                    time(hour=14),
                ),
                timezone.get_current_timezone(),
            )

            published_at = deadline - timedelta(
                hours=4
            )

            reserved_at = deadline - timedelta(
                hours=2
            )

            collected_at = deadline - timedelta(
                minutes=30
            )

            for index, (category, label) in enumerate(
                categories
            ):

                title = (
                    f"[DEMO] {day.isoformat()} "
                    f"{label}"
                )

                if FoodListing.objects.filter(
                    provider=provider,
                    title=title,
                ).exists():

                    listings_skipped += 1
                    continue

                demand = (
                    8
                    + index * 3
                    + (day.toordinal() % 5) * 2
                    + day.weekday() % 3
                )

                uncollected = max(
                    1,
                    demand // 5,
                )

                collected = demand - uncollected

                total = demand + 4

                listing = FoodListing.objects.create(
                    provider=provider,
                    title=title,
                    description=(
                        "Synthetic historical food listing "
                        "for demonstration purposes only."
                    ),
                    dietary_category=category,
                    pickup_location="[DEMO] Campus Cafeteria",
                    total_portions=total,
                    remaining_portions=total - demand,
                    collection_deadline=deadline,
                    status=FoodListing.Status.EXPIRED,
                )

                FoodListing.objects.filter(
                    pk=listing.pk
                ).update(
                    created_at=published_at,
                    updated_at=deadline,
                )

                collected_reservation = (
                    Reservation.objects.create(
                        listing=listing,
                        user=student,
                        portions_reserved=collected,
                        status=Reservation.Status.COLLECTED,
                        collected_at=collected_at,
                    )
                )

                expired_reservation = (
                    Reservation.objects.create(
                        listing=listing,
                        user=student,
                        portions_reserved=uncollected,
                        status=Reservation.Status.EXPIRED,
                        expired_at=deadline,
                    )
                )

                Reservation.objects.filter(
                    pk__in=[
                        collected_reservation.pk,
                        expired_reservation.pk,
                    ]
                ).update(
                    reserved_at=reserved_at
                )

                points = (
                    collected
                    * settings.POINTS_PER_PORTION
                )

                point_log = ProviderPointLog.objects.create(
                    provider=provider,
                    reservation=collected_reservation,
                    points_awarded=points,
                    reason="Synthetic demo food collection",
                )

                ProviderPointLog.objects.filter(
                    pk=point_log.pk
                ).update(
                    awarded_at=collected_at
                )

                listings_created += 1
                reservations_created += 2
                points_created += points

        total_points = (
            ProviderPointLog.objects.filter(
                provider=provider
            ).aggregate(
                total=Sum("points_awarded")
            )["total"] or 0
        )

        FoodProviderProfile.objects.filter(
            pk=provider.pk
        ).update(
            total_points=total_points
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Demo data generation completed."
            )
        )

        self.stdout.write(
            f"Historical period: "
            f"{history_start} to "
            f"{current_monday - timedelta(days=1)}"
        )

        self.stdout.write(
            f"Listings created: {listings_created}"
        )

        self.stdout.write(
            f"Listings skipped: {listings_skipped}"
        )

        self.stdout.write(
            f"Reservations created: {reservations_created}"
        )

        self.stdout.write(
            f"Points generated: {points_created}"
        )
