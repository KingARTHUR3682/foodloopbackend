from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, connections, close_old_connections
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User, FoodProviderProfile
from analytics.models import Notification, ProviderPointLog
from analytics.points import award_collection_points
from listings.models import FoodListing
from listings.services import (
    create_listing,
    close_listing,
    expire_overdue_listings,
)

from .models import Reservation
from .services import (
    ReservationConflict,
    reserve_food,
    cancel_reservation,
    verify_collection,
)


class ReservationFixtures:

    PASSWORD = "FoodLoop-Test!2026"

    @classmethod
    def create_fixtures(cls):
        cls.admin = User.objects.create_superuser(
            email="admin@mmu.edu.my",
            full_name="Test Administrator",
            password=cls.PASSWORD,
        )

        cls.student = User.objects.create_user(
            email="student@student.mmu.edu.my",
            full_name="Test Student",
            password=cls.PASSWORD,
        )

        cls.other_student = User.objects.create_user(
            email="otherstudent@student.mmu.edu.my",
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
                "total_portions": 10,
                "collection_deadline": (
                    timezone.now() + timedelta(hours=2)
                ),
            },
        )


class ReservationTests(
    ReservationFixtures,
    TestCase,
):

    @classmethod
    def setUpTestData(cls):
        cls.create_fixtures()

    def make_reservation(self, quantity=3):
        return reserve_food(
            self.student,
            self.listing.pk,
            quantity,
        )

    def make_overdue(self):
        FoodListing.objects.filter(
            pk=self.listing.pk
        ).update(
            collection_deadline=(
                timezone.now() - timedelta(minutes=1)
            )
        )

    def test_successful_reservation(self):
        reservation = self.make_reservation()

        self.listing.refresh_from_db()

        self.assertEqual(
            reservation.status,
            Reservation.Status.RESERVED,
        )

        self.assertEqual(
            reservation.portions_reserved,
            3,
        )

        self.assertEqual(
            self.listing.remaining_portions,
            7,
        )

    def test_reservation_creates_notification(self):
        reservation = self.make_reservation()

        self.assertTrue(
            Notification.objects.filter(
                user=self.student,
                reservation=reservation,
                notification_type="BOOKING",
            ).exists()
        )

    def test_reserve_all_stock_marks_sold_out(self):
        self.make_reservation(quantity=10)

        self.listing.refresh_from_db()

        self.assertEqual(
            self.listing.remaining_portions,
            0,
        )

        self.assertEqual(
            self.listing.status,
            FoodListing.Status.SOLD_OUT,
        )

    def test_insufficient_stock_rejected(self):
        with self.assertRaises(ReservationConflict):
            self.make_reservation(quantity=11)

        self.listing.refresh_from_db()

        self.assertEqual(
            self.listing.remaining_portions,
            10,
        )

        self.assertEqual(
            Reservation.objects.count(),
            0,
        )

    def test_invalid_quantity_rejected(self):
        for quantity in [0, -1, 1.5, True]:
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValidationError):
                    self.make_reservation(
                        quantity=quantity
                    )

    def test_expired_listing_cannot_be_reserved(self):
        self.make_overdue()

        with self.assertRaises(ReservationConflict):
            self.make_reservation()

    def test_closed_listing_cannot_be_reserved(self):
        close_listing(
            self.provider,
            self.listing.pk,
        )

        with self.assertRaises(ReservationConflict):
            self.make_reservation()

    def test_provider_cannot_reserve_food(self):
        with self.assertRaises(PermissionDenied):
            reserve_food(
                self.provider,
                self.listing.pk,
                1,
            )

    def test_suspended_provider_listing_unavailable(self):
        self.provider.account_status = (
            User.AccountStatus.SUSPENDED
        )

        self.provider.save()

        with self.assertRaises(ReservationConflict):
            self.make_reservation()

    def test_unique_qr_and_backup_codes(self):
        first = self.make_reservation(quantity=1)
        second = self.make_reservation(quantity=1)

        self.assertNotEqual(
            first.qr_token,
            second.qr_token,
        )

        self.assertNotEqual(
            first.short_code,
            second.short_code,
        )

        self.assertRegex(
            first.short_code,
            r"^FL-[A-Z2-9]{4}-[A-Z2-9]{4}$",
        )

    def test_cancel_restores_stock(self):
        reservation = self.make_reservation()

        cancel_reservation(
            self.student,
            reservation.pk,
        )

        reservation.refresh_from_db()
        self.listing.refresh_from_db()

        self.assertEqual(
            reservation.status,
            Reservation.Status.CANCELLED,
        )

        self.assertIsNotNone(
            reservation.cancelled_at
        )

        self.assertEqual(
            self.listing.remaining_portions,
            10,
        )

    def test_cancel_reopens_sold_out_listing(self):
        reservation = self.make_reservation(
            quantity=10
        )

        cancel_reservation(
            self.student,
            reservation.pk,
        )

        self.listing.refresh_from_db()

        self.assertEqual(
            self.listing.status,
            FoodListing.Status.AVAILABLE,
        )

        self.assertEqual(
            self.listing.remaining_portions,
            10,
        )

    def test_cancel_keeps_closed_listing_closed(self):
        reservation = self.make_reservation()

        close_listing(
            self.provider,
            self.listing.pk,
        )

        cancel_reservation(
            self.student,
            reservation.pk,
        )

        self.listing.refresh_from_db()

        self.assertEqual(
            self.listing.status,
            FoodListing.Status.CLOSED,
        )

        self.assertEqual(
            self.listing.remaining_portions,
            10,
        )

    def test_cannot_cancel_twice(self):
        reservation = self.make_reservation()

        cancel_reservation(
            self.student,
            reservation.pk,
        )

        with self.assertRaises(ValidationError):
            cancel_reservation(
                self.student,
                reservation.pk,
            )

        self.listing.refresh_from_db()

        self.assertEqual(
            self.listing.remaining_portions,
            10,
        )

    def test_other_student_cannot_cancel_reservation(self):
        reservation = self.make_reservation()

        with self.assertRaises(PermissionDenied):
            cancel_reservation(
                self.other_student,
                reservation.pk,
            )

    def test_cannot_cancel_after_deadline(self):
        reservation = self.make_reservation()

        self.make_overdue()

        with self.assertRaises(ValidationError):
            cancel_reservation(
                self.student,
                reservation.pk,
            )

    def test_qr_collection_successful(self):
        reservation = self.make_reservation()

        verify_collection(
            self.provider,
            str(reservation.qr_token),
        )

        reservation.refresh_from_db()
        self.listing.refresh_from_db()

        self.assertEqual(
            reservation.status,
            Reservation.Status.COLLECTED,
        )

        self.assertIsNotNone(
            reservation.collected_at
        )

        # Collection must not deduct stock again.
        self.assertEqual(
            self.listing.remaining_portions,
            7,
        )

    def test_manual_backup_code_successful(self):
        reservation = self.make_reservation()

        verify_collection(
            self.provider,
            reservation.short_code.lower(),
        )

        reservation.refresh_from_db()

        self.assertEqual(
            reservation.status,
            Reservation.Status.COLLECTED,
        )

    def test_wrong_provider_cannot_verify(self):
        reservation = self.make_reservation()

        with self.assertRaises(PermissionDenied):
            verify_collection(
                self.other_provider,
                reservation.short_code,
            )

        reservation.refresh_from_db()

        self.assertEqual(
            reservation.status,
            Reservation.Status.RESERVED,
        )

    def test_invalid_qr_code_rejected(self):
        with self.assertRaises(ValidationError):
            verify_collection(
                self.provider,
                "INVALID-CODE",
            )

    def test_expired_reservation_cannot_be_collected(self):
        reservation = self.make_reservation()

        self.make_overdue()
        expire_overdue_listings()

        with self.assertRaises(ValidationError):
            verify_collection(
                self.provider,
                reservation.short_code,
            )

    def test_overdue_reservation_rejected_before_scheduler(self):
        reservation = self.make_reservation()

        self.make_overdue()

        with self.assertRaises(ValidationError):
            verify_collection(
                self.provider,
                reservation.short_code,
            )

    def test_cancelled_reservation_cannot_be_collected(self):
        reservation = self.make_reservation()

        cancel_reservation(
            self.student,
            reservation.pk,
        )

        with self.assertRaises(ValidationError):
            verify_collection(
                self.provider,
                reservation.short_code,
            )

    def test_closed_listing_existing_reservation_can_collect(self):
        reservation = self.make_reservation()

        close_listing(
            self.provider,
            self.listing.pk,
        )

        verify_collection(
            self.provider,
            reservation.short_code,
        )

        reservation.refresh_from_db()

        self.assertEqual(
            reservation.status,
            Reservation.Status.COLLECTED,
        )

    def test_points_awarded_correctly(self):
        reservation = self.make_reservation(
            quantity=3
        )

        verify_collection(
            self.provider,
            reservation.short_code,
        )

        self.profile.refresh_from_db()

        point_log = ProviderPointLog.objects.get(
            reservation=reservation
        )

        self.assertEqual(
            point_log.points_awarded,
            30,
        )

        self.assertEqual(
            self.profile.total_points,
            30,
        )

    def test_duplicate_scan_does_not_award_points_twice(self):
        reservation = self.make_reservation()

        verify_collection(
            self.provider,
            reservation.short_code,
        )

        with self.assertRaises(ValidationError):
            verify_collection(
                self.provider,
                reservation.short_code,
            )

        self.profile.refresh_from_db()

        self.assertEqual(
            self.profile.total_points,
            30,
        )

        self.assertEqual(
            ProviderPointLog.objects.filter(
                reservation=reservation
            ).count(),
            1,
        )

    def test_points_service_is_idempotent(self):
        reservation = self.make_reservation()

        verify_collection(
            self.provider,
            reservation.short_code,
        )

        _, created = award_collection_points(
            reservation
        )

        self.profile.refresh_from_db()

        self.assertFalse(created)

        self.assertEqual(
            self.profile.total_points,
            30,
        )

    def test_uncollected_reservation_cannot_earn_points(self):
        reservation = self.make_reservation()

        with self.assertRaises(ValidationError):
            award_collection_points(
                reservation
            )

        self.assertEqual(
            ProviderPointLog.objects.count(),
            0,
        )

    def test_collection_creates_feedback_notification(self):
        reservation = self.make_reservation()

        verify_collection(
            self.provider,
            reservation.short_code,
        )

        self.assertTrue(
            Notification.objects.filter(
                user=self.student,
                reservation=reservation,
                notification_type="FEEDBACK",
            ).exists()
        )

    def test_collected_reservation_cannot_cancel(self):
        reservation = self.make_reservation()

        verify_collection(
            self.provider,
            reservation.short_code,
        )

        with self.assertRaises(ValidationError):
            cancel_reservation(
                self.student,
                reservation.pk,
            )

    def test_reserve_endpoint_successful(self):
        self.client.force_login(
            self.student
        )

        response = self.client.post(
            reverse(
                "reservations:reserve",
                args=[self.listing.pk],
            ),
            {"quantity": 3},
        )

        reservation = Reservation.objects.get(
            user=self.student
        )

        self.assertRedirects(
            response,
            reverse(
                "reservations:detail",
                args=[reservation.pk],
            ),
        )

    def test_insufficient_stock_returns_409(self):
        self.client.force_login(
            self.student
        )

        response = self.client.post(
            reverse(
                "reservations:reserve",
                args=[self.listing.pk],
            ),
            {"quantity": 100},
        )

        self.assertEqual(
            response.status_code,
            409,
        )

    def test_reserve_requires_post(self):
        self.client.force_login(
            self.student
        )

        response = self.client.get(
            reverse(
                "reservations:reserve",
                args=[self.listing.pk],
            )
        )

        self.assertEqual(
            response.status_code,
            405,
        )

    def test_qr_endpoint_returns_png(self):
        reservation = self.make_reservation()

        self.client.force_login(
            self.student
        )

        response = self.client.get(
            reverse(
                "reservations:qr",
                args=[reservation.pk],
            )
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response["Content-Type"],
            "image/png",
        )

        self.assertTrue(
            response.content.startswith(
                b"\x89PNG\r\n\x1a\n"
            )
        )

    def test_other_student_cannot_access_qr(self):
        reservation = self.make_reservation()

        self.client.force_login(
            self.other_student
        )

        response = self.client.get(
            reverse(
                "reservations:qr",
                args=[reservation.pk],
            )
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_collected_qr_is_no_longer_available(self):
        reservation = self.make_reservation()

        verify_collection(
            self.provider,
            reservation.short_code,
        )

        self.client.force_login(
            self.student
        )

        response = self.client.get(
            reverse(
                "reservations:qr",
                args=[reservation.pk],
            )
        )

        self.assertEqual(
            response.status_code,
            409,
        )

    def test_my_reservations_only_shows_own_records(self):
        own = self.make_reservation(quantity=1)

        other = reserve_food(
            self.other_student,
            self.listing.pk,
            1,
        )

        self.client.force_login(
            self.student
        )

        response = self.client.get(
            reverse("reservations:my_reservations")
        )

        reservations = list(
            response.context["reservations"]
        )

        self.assertIn(own, reservations)
        self.assertNotIn(other, reservations)

    def test_student_cannot_access_verification_page(self):
        self.client.force_login(
            self.student
        )

        response = self.client.get(
            reverse("reservations:verify")
        )

        self.assertEqual(
            response.status_code,
            403,
        )


@skipUnless(
    connection.vendor == "mysql",
    "Concurrency tests require MySQL.",
)
class ReservationConcurrencyTests(
    ReservationFixtures,
    TransactionTestCase,
):

    def setUp(self):
        self.create_fixtures()

    def run_concurrent_workers(self, worker, arguments):
        with ThreadPoolExecutor(
            max_workers=len(arguments)
        ) as executor:

            futures = [
                executor.submit(worker, *args)
                for args in arguments
            ]

            return [
                future.result(timeout=60)
                for future in futures
            ]

    def test_concurrent_reservations_prevent_overselling(self):
        listing_id = self.listing.pk

        barrier = Barrier(2)

        def worker(user_id):
            close_old_connections()

            try:
                user = User.objects.get(
                    pk=user_id
                )

                barrier.wait(timeout=15)

                try:
                    reserve_food(
                        user,
                        listing_id,
                        7,
                    )

                    return "SUCCESS"

                except ReservationConflict:
                    return "REJECTED"

            finally:
                connections.close_all()

        results = self.run_concurrent_workers(
            worker,
            [
                (self.student.pk,),
                (self.other_student.pk,),
            ],
        )

        self.listing.refresh_from_db()

        self.assertCountEqual(
            results,
            ["SUCCESS", "REJECTED"],
        )

        self.assertEqual(
            self.listing.remaining_portions,
            3,
        )

        self.assertEqual(
            Reservation.objects.filter(
                listing_id=listing_id
            ).count(),
            1,
        )

    def test_concurrent_qr_verification_awards_points_once(self):
        reservation = reserve_food(
            self.student,
            self.listing.pk,
            3,
        )

        provider_id = self.provider.pk
        code = reservation.short_code

        barrier = Barrier(2)

        def worker():
            close_old_connections()

            try:
                provider = User.objects.get(
                    pk=provider_id
                )

                barrier.wait(timeout=15)

                try:
                    verify_collection(
                        provider,
                        code,
                    )

                    return "SUCCESS"

                except ValidationError:
                    return "REJECTED"

            finally:
                connections.close_all()

        results = self.run_concurrent_workers(
            worker,
            [(), ()],
        )

        self.profile.refresh_from_db()
        reservation.refresh_from_db()

        self.assertCountEqual(
            results,
            ["SUCCESS", "REJECTED"],
        )

        self.assertEqual(
            reservation.status,
            Reservation.Status.COLLECTED,
        )

        self.assertEqual(
            self.profile.total_points,
            30,
        )

        self.assertEqual(
            ProviderPointLog.objects.filter(
                reservation=reservation
            ).count(),
            1,
        )
