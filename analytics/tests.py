from datetime import datetime, time, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User, FoodProviderProfile
from listings.models import FoodListing
from listings.services import create_listing
from reservations.models import Reservation
from reservations.services import (
    reserve_food,
    cancel_reservation,
    verify_collection,
)

from .models import (
    Feedback,
    Notification,
    WasteForecastReport,
)
from .services import (
    submit_feedback,
    get_notifications,
    mark_notification_read,
    mark_all_notifications_read,
    send_deadline_reminders,
)
from .reporting import (
    get_provider_leaderboard,
    generate_waste_report,
    generate_demand_forecast,
)


@override_settings(
    FORECAST_WEEKS=4,
    DEADLINE_REMINDER_MINUTES=30,
    POINTS_PER_PORTION=10,
)
class AnalyticsTests(TestCase):

    PASSWORD = "FoodLoop-Test!2026"

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(
            email="admin@mmu.edu.my",
            full_name="Test Administrator",
            password=cls.PASSWORD,
        )

        cls.coordinator = User.objects.create_user(
            email="coordinator@mmu.edu.my",
            full_name="Test Coordinator",
            password=cls.PASSWORD,
            role=User.Role.COORDINATOR,
            account_status=User.AccountStatus.ACTIVE,
        )

        cls.student = User.objects.create_user(
            email="student@student.mmu.edu.my",
            full_name="Test Student",
            password=cls.PASSWORD,
        )

        cls.other_student = User.objects.create_user(
            email="other@student.mmu.edu.my",
            full_name="Other Student",
            password=cls.PASSWORD,
        )

        cls.provider = User.objects.create_user(
            email="provider@mmu.edu.my",
            full_name="Test Provider",
            password=cls.PASSWORD,
            role=User.Role.PROVIDER,
            account_status=User.AccountStatus.ACTIVE,
        )

        cls.profile = FoodProviderProfile.objects.create(
            user=cls.provider,
            organization_name="Campus Cafeteria",
            provider_type="CAFETERIA",
            campus_location="Block A",
            approved_by=cls.admin,
            approved_at=timezone.now(),
        )

        cls.other_provider = User.objects.create_user(
            email="otherprovider@mmu.edu.my",
            full_name="Other Provider",
            password=cls.PASSWORD,
            role=User.Role.PROVIDER,
            account_status=User.AccountStatus.ACTIVE,
        )

        cls.other_profile = FoodProviderProfile.objects.create(
            user=cls.other_provider,
            organization_name="Other Cafeteria",
            provider_type="CAFETERIA",
            campus_location="Block B",
            approved_by=cls.admin,
            approved_at=timezone.now(),
        )

        cls.listing = create_listing(
            cls.provider,
            {
                "title": "Chicken Rice",
                "description": "Fresh surplus food",
                "dietary_category": "HALAL",
                "pickup_location": "Block A",
                "total_portions": 20,
                "collection_deadline": (
                    timezone.now() + timedelta(hours=2)
                ),
            },
        )

    def make_reservation(self, quantity=3):
        return reserve_food(
            self.student,
            self.listing.pk,
            quantity,
        )

    def make_collected_reservation(self):
        reservation = self.make_reservation()

        verify_collection(
            self.provider,
            reservation.short_code,
        )

        reservation.refresh_from_db()

        return reservation

    def make_notification(self, user):
        return Notification.objects.create(
            user=user,
            notification_type="BOOKING",
            message="Test notification",
        )

    def set_deadline(self, minutes):
        FoodListing.objects.filter(
            pk=self.listing.pk
        ).update(
            collection_deadline=(
                timezone.now()
                + timedelta(minutes=minutes)
            )
        )

    def make_historical_listing(
        self,
        date,
        total,
        demand,
        reservation_status,
        category="HALAL",
    ):
        deadline = timezone.make_aware(
            datetime.combine(
                date,
                time(hour=12),
            ),
            timezone.get_current_timezone(),
        )

        listing = FoodListing.objects.create(
            provider=self.profile,
            title="Historical Test Food",
            description="Historical test fixture",
            dietary_category=category,
            pickup_location="Block A",
            total_portions=total,
            remaining_portions=total - demand,
            collection_deadline=deadline,
            status=FoodListing.Status.EXPIRED,
        )

        if demand > 0:

            reservation = Reservation.objects.create(
                listing=listing,
                user=self.student,
                portions_reserved=demand,
                status=reservation_status,
                collected_at=(
                    deadline - timedelta(minutes=10)
                    if reservation_status
                    == Reservation.Status.COLLECTED
                    else None
                ),
                expired_at=(
                    deadline
                    if reservation_status
                    == Reservation.Status.EXPIRED
                    else None
                ),
            )

            Reservation.objects.filter(
                pk=reservation.pk
            ).update(
                reserved_at=(
                    deadline - timedelta(hours=1)
                )
            )

        return listing

    # --------------------------------
    # Feedback Tests
    # --------------------------------

    def test_collected_reservation_accepts_feedback(self):
        reservation = self.make_collected_reservation()

        feedback = submit_feedback(
            self.student,
            reservation.pk,
            5,
            "Very good food!",
        )

        self.assertEqual(feedback.rating, 5)
        self.assertEqual(
            feedback.comment,
            "Very good food!",
        )

        self.assertTrue(
            Notification.objects.filter(
                user=self.provider,
                reservation=reservation,
                notification_type="FEEDBACK",
            ).exists()
        )

    def test_uncollected_reservation_rejects_feedback(self):
        reservation = self.make_reservation()

        with self.assertRaises(ValidationError):
            submit_feedback(
                self.student,
                reservation.pk,
                5,
            )

    def test_cancelled_reservation_rejects_feedback(self):
        reservation = self.make_reservation()

        cancel_reservation(
            self.student,
            reservation.pk,
        )

        with self.assertRaises(ValidationError):
            submit_feedback(
                self.student,
                reservation.pk,
                5,
            )

    def test_other_student_cannot_submit_feedback(self):
        reservation = self.make_collected_reservation()

        with self.assertRaises(PermissionDenied):
            submit_feedback(
                self.other_student,
                reservation.pk,
                5,
            )

    def test_duplicate_feedback_rejected(self):
        reservation = self.make_collected_reservation()

        submit_feedback(
            self.student,
            reservation.pk,
            5,
        )

        with self.assertRaises(ValidationError):
            submit_feedback(
                self.student,
                reservation.pk,
                1,
            )

        self.assertEqual(
            Feedback.objects.filter(
                reservation=reservation
            ).count(),
            1,
        )

    def test_invalid_feedback_rating_rejected(self):
        reservation = self.make_collected_reservation()

        for rating in [0, 6, -1, 2.5, True]:

            with self.subTest(rating=rating):
                with self.assertRaises(ValidationError):
                    submit_feedback(
                        self.student,
                        reservation.pk,
                        rating,
                    )

        self.assertEqual(
            Feedback.objects.count(),
            0,
        )

    def test_feedback_endpoint_successful(self):
        reservation = self.make_collected_reservation()

        self.client.force_login(self.student)

        response = self.client.post(
            reverse(
                "analytics:feedback",
                args=[reservation.pk],
            ),
            {
                "rating": 4,
                "comment": "Good meal",
            },
        )

        self.assertRedirects(
            response,
            reverse(
                "reservations:detail",
                args=[reservation.pk],
            ),
        )

        self.assertTrue(
            Feedback.objects.filter(
                reservation=reservation,
                rating=4,
            ).exists()
        )

    # --------------------------------
    # Notification Tests
    # --------------------------------

    def test_notifications_only_show_own_records(self):
        own = self.make_notification(
            self.student
        )

        other = self.make_notification(
            self.other_student
        )

        notifications = list(
            get_notifications(self.student)
        )

        self.assertIn(own, notifications)
        self.assertNotIn(other, notifications)

    def test_mark_notification_read(self):
        notification = self.make_notification(
            self.student
        )

        mark_notification_read(
            self.student,
            notification.pk,
        )

        notification.refresh_from_db()

        self.assertTrue(notification.is_read)

    def test_cannot_read_other_users_notification(self):
        notification = self.make_notification(
            self.other_student
        )

        with self.assertRaises(PermissionDenied):
            mark_notification_read(
                self.student,
                notification.pk,
            )

        notification.refresh_from_db()

        self.assertFalse(notification.is_read)

    def test_mark_all_read_only_updates_own_records(self):
        first = self.make_notification(
            self.student
        )

        second = self.make_notification(
            self.student
        )

        other = self.make_notification(
            self.other_student
        )

        count = mark_all_notifications_read(
            self.student
        )

        first.refresh_from_db()
        second.refresh_from_db()
        other.refresh_from_db()

        self.assertEqual(count, 2)
        self.assertTrue(first.is_read)
        self.assertTrue(second.is_read)
        self.assertFalse(other.is_read)

    def test_mark_read_requires_post(self):
        notification = self.make_notification(
            self.student
        )

        self.client.force_login(self.student)

        response = self.client.get(
            reverse(
                "analytics:mark_read",
                args=[notification.pk],
            )
        )

        self.assertEqual(response.status_code, 405)

    # --------------------------------
    # Reminder Tests
    # --------------------------------

    def test_reminder_generated_within_30_minutes(self):
        reservation = self.make_reservation()

        self.set_deadline(20)

        count = send_deadline_reminders()

        self.assertEqual(count, 1)

        self.assertTrue(
            Notification.objects.filter(
                reservation=reservation,
                user=self.student,
                notification_type="REMINDER",
            ).exists()
        )

        second_count = send_deadline_reminders()

        self.assertEqual(second_count, 0)

        self.assertEqual(
            Notification.objects.filter(
                reservation=reservation,
                notification_type="REMINDER",
            ).count(),
            1,
        )

    def test_reminder_not_sent_too_early(self):
        self.make_reservation()

        self.set_deadline(60)

        self.assertEqual(
            send_deadline_reminders(),
            0,
        )

    def test_reminder_not_sent_after_deadline(self):
        self.make_reservation()

        self.set_deadline(-5)

        self.assertEqual(
            send_deadline_reminders(),
            0,
        )

    def test_cancelled_and_collected_reservations_no_reminder(self):
        cancelled = self.make_reservation()

        cancel_reservation(
            self.student,
            cancelled.pk,
        )

        self.make_collected_reservation()

        self.set_deadline(20)

        self.assertEqual(
            send_deadline_reminders(),
            0,
        )

    def test_scheduler_generates_reminder(self):
        reservation = self.make_reservation()

        self.set_deadline(20)

        call_command("expire_listings")

        self.assertTrue(
            Notification.objects.filter(
                reservation=reservation,
                notification_type="REMINDER",
            ).exists()
        )

    # --------------------------------
    # Leaderboard Tests
    # --------------------------------

    def test_leaderboard_sorted_and_excludes_suspended(self):
        self.profile.total_points = 30
        self.profile.save()

        self.other_profile.total_points = 100
        self.other_profile.save()

        leaderboard = get_provider_leaderboard()

        self.assertEqual(
            leaderboard[0]["provider"].pk,
            self.other_profile.pk,
        )

        self.other_provider.account_status = (
            User.AccountStatus.SUSPENDED
        )

        self.other_provider.save()

        leaderboard = get_provider_leaderboard()

        self.assertEqual(len(leaderboard), 1)

        self.assertEqual(
            leaderboard[0]["provider"].pk,
            self.profile.pk,
        )

    def test_equal_points_receive_equal_rank(self):
        self.profile.total_points = 30
        self.profile.save()

        self.other_profile.total_points = 30
        self.other_profile.save()

        leaderboard = get_provider_leaderboard()

        self.assertEqual(
            [row["rank"] for row in leaderboard],
            [1, 1],
        )

    # --------------------------------
    # Waste Reporting Tests
    # --------------------------------

    def test_waste_report_calculation(self):
        yesterday = (
            timezone.localdate()
            - timedelta(days=1)
        )

        self.make_historical_listing(
            date=yesterday,
            total=20,
            demand=15,
            reservation_status=(
                Reservation.Status.COLLECTED
            ),
        )

        self.make_historical_listing(
            date=yesterday,
            total=10,
            demand=4,
            reservation_status=(
                Reservation.Status.EXPIRED
            ),
        )

        # Outside the reporting period.
        self.make_historical_listing(
            date=yesterday - timedelta(days=2),
            total=100,
            demand=0,
            reservation_status=(
                Reservation.Status.EXPIRED
            ),
        )

        report = generate_waste_report(
            yesterday,
            yesterday,
        )

        self.assertEqual(
            report["listing_count"],
            2,
        )

        self.assertEqual(
            report["total_portions"],
            30,
        )

        self.assertEqual(
            report["saved_portions"],
            15,
        )

        self.assertEqual(
            report["expired_portions"],
            15,
        )

        self.assertEqual(
            report["saved_percentage"],
            50,
        )

    def test_empty_waste_report(self):
        date = (
            timezone.localdate()
            - timedelta(days=30)
        )

        report = generate_waste_report(
            date,
            date,
        )

        self.assertEqual(
            report["total_portions"],
            0,
        )

        self.assertEqual(
            report["saved_percentage"],
            0,
        )

    # --------------------------------
    # Demand Forecast Tests
    # --------------------------------

    def test_four_week_rolling_average(self):
        today = timezone.localdate()

        monday = today - timedelta(
            days=today.weekday()
        )

        for weeks_ago, demand in enumerate(
            [35, 25, 30, 20],
            start=1,
        ):
            self.make_historical_listing(
                date=monday - timedelta(
                    weeks=weeks_ago
                ),
                total=demand + 5,
                demand=demand,
                reservation_status=(
                    Reservation.Status.EXPIRED
                ),
            )

        forecast = generate_demand_forecast()

        halal_label = str(
            dict(
                FoodListing.DietaryCategory.choices
            )["HALAL"]
        )

        halal = next(
            dataset
            for dataset in forecast["datasets"]
            if dataset["label"] == halal_label
        )

        self.assertAlmostEqual(
            halal["data"][0],
            27.5,
        )

        self.assertEqual(
            forecast["coverage"]["HALAL"][0],
            4,
        )

        self.assertEqual(
            forecast["historical_listing_count"],
            4,
        )

    def test_sparse_forecast_has_warning(self):
        forecast = generate_demand_forecast()

        self.assertTrue(
            forecast["sparse_data"]
        )

        self.assertEqual(
            forecast["historical_listing_count"],
            0,
        )

        for dataset in forecast["datasets"]:
            self.assertEqual(
                dataset["data"],
                [None] * 7,
            )

    # --------------------------------
    # Report Access and Snapshot Tests
    # --------------------------------

    def test_report_role_access(self):
        for user, expected in [
            (self.student, 403),
            (self.provider, 403),
            (self.admin, 200),
            (self.coordinator, 200),
        ]:

            with self.subTest(role=user.role):

                self.client.force_login(user)

                response = self.client.get(
                    reverse("analytics:reports")
                )

                self.assertEqual(
                    response.status_code,
                    expected,
                )

    def test_report_snapshot_saved(self):
        yesterday = (
            timezone.localdate()
            - timedelta(days=1)
        )

        listing = self.make_historical_listing(
            date=yesterday,
            total=20,
            demand=15,
            reservation_status=(
                Reservation.Status.COLLECTED
            ),
        )

        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("analytics:reports"),
            {
                "period_start": yesterday.isoformat(),
                "period_end": yesterday.isoformat(),
            },
        )

        report = WasteForecastReport.objects.get(
            generated_by=self.admin
        )

        self.assertRedirects(
            response,
            reverse(
                "analytics:report_snapshot",
                args=[report.pk],
            ),
        )

        self.assertEqual(
            report.saved_portions,
            15,
        )

        self.assertEqual(
            report.expired_portions,
            5,
        )

        # Simulate a later change to underlying test data.
        FoodListing.objects.filter(
            pk=listing.pk
        ).update(
            total_portions=30
        )

        response = self.client.get(
            reverse(
                "analytics:report_snapshot",
                args=[report.pk],
            )
        )

        self.assertEqual(
            response.context["waste_report"]["total_portions"],
            20,
        )

        self.assertIn(
            "forecast",
            report.forecast_payload,
        )

    def test_other_user_cannot_access_report_snapshot(self):
        today = timezone.localdate()

        self.client.force_login(self.admin)

        self.client.post(
            reverse("analytics:reports"),
            {
                "period_start": today.isoformat(),
                "period_end": today.isoformat(),
            },
        )

        report = WasteForecastReport.objects.get(
            generated_by=self.admin
        )

        self.client.force_login(
            self.coordinator
        )

        response = self.client.get(
            reverse(
                "analytics:report_snapshot",
                args=[report.pk],
            )
        )

        self.assertEqual(
            response.status_code,
            404,
        )

    def test_invalid_report_date_range(self):
        today = timezone.localdate()

        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("analytics:reports"),
            {
                "period_start": today.isoformat(),
                "period_end": (
                    today - timedelta(days=1)
                ).isoformat(),
            },
        )

        self.assertEqual(
            response.status_code,
            400,
        )

        self.assertTrue(
            response.context["form"].errors
        )
