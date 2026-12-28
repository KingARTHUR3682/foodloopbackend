from io import StringIO

from django.core.management import call_command, CommandError
from django.db.models import Sum
from django.test import TestCase, override_settings

from accounts.models import User, FoodProviderProfile
from listings.models import FoodListing
from reservations.models import Reservation

from .models import ProviderPointLog
from .reporting import generate_demand_forecast


@override_settings(
    DEBUG=True,
    FORECAST_WEEKS=4,
    POINTS_PER_PORTION=10,
)
class DemoDataTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.admin = User.objects.create_superuser(
            email="admin@mmu.edu.my",
            full_name="Test Administrator",
            password="FoodLoop-Test!2026",
        )

    def run_seeder(self):

        call_command(
            "seed_demo_data",
            admin_email=self.admin.email,
            confirm_demo=True,
            stdout=StringIO(),
        )

    def test_demo_data_generated_correctly(self):

        self.run_seeder()

        listings = FoodListing.objects.filter(
            title__startswith="[DEMO]"
        )

        expected_listings = (
            28 * len(FoodListing.DietaryCategory.choices)
        )

        self.assertEqual(
            listings.count(),
            expected_listings,
        )

        self.assertEqual(
            Reservation.objects.filter(
                listing__in=listings
            ).count(),
            expected_listings * 2,
        )

        self.assertEqual(
            ProviderPointLog.objects.filter(
                reservation__listing__in=listings
            ).count(),
            expected_listings,
        )

        provider = FoodProviderProfile.objects.get(
            user__email=(
                "foodloop-demo-provider@example.invalid"
            )
        )

        expected_points = (
            ProviderPointLog.objects.filter(
                provider=provider
            ).aggregate(
                total=Sum("points_awarded")
            )["total"]
        )

        self.assertEqual(
            provider.total_points,
            expected_points,
        )

        self.assertFalse(
            provider.user.has_usable_password()
        )

    def test_demo_data_is_idempotent(self):

        self.run_seeder()

        first_counts = (
            FoodListing.objects.count(),
            Reservation.objects.count(),
            ProviderPointLog.objects.count(),
        )

        self.run_seeder()

        second_counts = (
            FoodListing.objects.count(),
            Reservation.objects.count(),
            ProviderPointLog.objects.count(),
        )

        self.assertEqual(
            first_counts,
            second_counts,
        )

    def test_demo_data_supports_complete_forecast(self):

        self.run_seeder()

        forecast = generate_demand_forecast()

        self.assertFalse(
            forecast["sparse_data"]
        )

        for dataset in forecast["datasets"]:

            self.assertEqual(
                len(dataset["data"]),
                7,
            )

            for value in dataset["data"]:
                self.assertIsNotNone(value)
                self.assertGreater(value, 0)

    @override_settings(DEBUG=False)
    def test_demo_data_disabled_in_production(self):

        with self.assertRaises(CommandError):
            self.run_seeder()

        self.assertFalse(
            FoodListing.objects.filter(
                title__startswith="[DEMO]"
            ).exists()
        )

    def test_demo_data_requires_confirmation(self):

        with self.assertRaises(CommandError):

            call_command(
                "seed_demo_data",
                admin_email=self.admin.email,
                stdout=StringIO(),
            )
