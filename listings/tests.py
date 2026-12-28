from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User, FoodProviderProfile
from analytics.models import Notification
from reservations.models import Reservation

from .models import FoodListing
from .services import (
    create_listing,
    update_listing,
    close_listing,
    get_available_listings,
    expire_overdue_listings,
)


class FoodListingTests(TestCase):

    PASSWORD = "FoodLoop-Test!2026"

    @classmethod
    def setUpTestData(cls):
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
            email="other@mmu.edu.my",
            full_name="Other Provider",
            password=cls.PASSWORD,
            role=User.Role.PROVIDER,
            account_status=User.AccountStatus.ACTIVE,
        )

        FoodProviderProfile.objects.create(
            user=cls.other_provider,
            organization_name="Other Cafeteria",
            provider_type="CAFETERIA",
            campus_location="Block B",
            approved_by=cls.admin,
            approved_at=timezone.now(),
        )

        cls.pending_provider = User.objects.create_user(
            email="pending@mmu.edu.my",
            full_name="Pending Provider",
            password=cls.PASSWORD,
            role=User.Role.PROVIDER,
        )

    def listing_data(self, **overrides):
        data = {
            "title": "Chicken Rice",
            "description": "Fresh surplus food",
            "dietary_category": "HALAL",
            "pickup_location": "Block A",
            "total_portions": 20,
            "collection_deadline": (
                timezone.now() + timedelta(hours=2)
            ),
        }

        data.update(overrides)

        return data

    def make_listing(self, **overrides):
        return create_listing(
            self.provider,
            self.listing_data(**overrides),
        )

    def make_overdue(self, listing):
        FoodListing.objects.filter(
            pk=listing.pk
        ).update(
            collection_deadline=(
                timezone.now() - timedelta(minutes=5)
            )
        )

        listing.refresh_from_db()

    def make_reservation(self, listing, quantity=5):
        reservation = Reservation.objects.create(
            listing=listing,
            user=self.student,
            portions_reserved=quantity,
        )

        listing.remaining_portions -= quantity

        if listing.remaining_portions == 0:
            listing.status = FoodListing.Status.SOLD_OUT

        listing.save()

        return reservation

    def test_provider_creates_listing(self):
        listing = self.make_listing()

        self.assertEqual(listing.provider, self.profile)
        self.assertEqual(listing.total_portions, 20)
        self.assertEqual(listing.remaining_portions, 20)

        self.assertEqual(
            listing.status,
            FoodListing.Status.AVAILABLE,
        )

    def test_student_cannot_create_listing(self):
        self.client.force_login(self.student)

        response = self.client.get(
            reverse("listings:create")
        )

        self.assertEqual(response.status_code, 403)

    def test_pending_provider_cannot_create_listing(self):
        with self.assertRaises(PermissionDenied):
            create_listing(
                self.pending_provider,
                self.listing_data(),
            )

    def test_zero_portions_rejected(self):
        with self.assertRaises(ValidationError):
            self.make_listing(total_portions=0)

    def test_negative_portions_rejected(self):
        with self.assertRaises(ValidationError):
            self.make_listing(total_portions=-5)

    def test_past_deadline_rejected(self):
        with self.assertRaises(ValidationError):
            self.make_listing(
                collection_deadline=(
                    timezone.now() - timedelta(hours=1)
                )
            )

    def test_provider_updates_listing(self):
        listing = self.make_listing()

        updated = update_listing(
            self.provider,
            listing.pk,
            self.listing_data(
                title="Updated Chicken Rice",
                total_portions=30,
            ),
        )

        self.assertEqual(
            updated.title,
            "Updated Chicken Rice",
        )

        self.assertEqual(updated.total_portions, 30)
        self.assertEqual(updated.remaining_portions, 30)

    def test_other_provider_cannot_edit_listing(self):
        listing = self.make_listing()

        self.client.force_login(self.other_provider)

        response = self.client.get(
            reverse(
                "listings:edit",
                args=[listing.pk],
            )
        )

        self.assertEqual(response.status_code, 403)

        with self.assertRaises(PermissionDenied):
            update_listing(
                self.other_provider,
                listing.pk,
                self.listing_data(),
            )

    def test_update_preserves_reserved_stock(self):
        listing = self.make_listing()

        self.make_reservation(listing, quantity=5)

        updated = update_listing(
            self.provider,
            listing.pk,
            self.listing_data(total_portions=30),
        )

        self.assertEqual(updated.remaining_portions, 25)

    def test_cannot_reduce_below_reserved_portions(self):
        listing = self.make_listing()

        self.make_reservation(listing, quantity=5)

        with self.assertRaises(ValidationError):
            update_listing(
                self.provider,
                listing.pk,
                self.listing_data(total_portions=4),
            )

        listing.refresh_from_db()

        self.assertEqual(listing.total_portions, 20)
        self.assertEqual(listing.remaining_portions, 15)

    def test_listing_becomes_sold_out(self):
        listing = self.make_listing()

        self.make_reservation(listing, quantity=5)

        updated = update_listing(
            self.provider,
            listing.pk,
            self.listing_data(total_portions=5),
        )

        self.assertEqual(updated.remaining_portions, 0)

        self.assertEqual(
            updated.status,
            FoodListing.Status.SOLD_OUT,
        )

    def test_restock_sold_out_listing(self):
        listing = self.make_listing(total_portions=5)

        self.make_reservation(listing, quantity=5)

        updated = update_listing(
            self.provider,
            listing.pk,
            self.listing_data(total_portions=10),
        )

        self.assertEqual(updated.remaining_portions, 5)

        self.assertEqual(
            updated.status,
            FoodListing.Status.AVAILABLE,
        )

    def test_provider_soft_closes_listing(self):
        listing = self.make_listing()

        close_listing(self.provider, listing.pk)

        listing.refresh_from_db()

        self.assertEqual(
            listing.status,
            FoodListing.Status.CLOSED,
        )

        self.assertTrue(
            FoodListing.objects.filter(
                pk=listing.pk
            ).exists()
        )

    def test_other_provider_cannot_close_listing(self):
        listing = self.make_listing()

        with self.assertRaises(PermissionDenied):
            close_listing(
                self.other_provider,
                listing.pk,
            )

    def test_closed_listing_cannot_be_edited(self):
        listing = self.make_listing()

        close_listing(self.provider, listing.pk)

        with self.assertRaises(ValidationError):
            update_listing(
                self.provider,
                listing.pk,
                self.listing_data(),
            )

    def test_catalog_excludes_unavailable_listings(self):
        available = self.make_listing(
            title="Available Food"
        )

        closed = self.make_listing(
            title="Closed Food"
        )

        close_listing(self.provider, closed.pk)

        overdue = self.make_listing(
            title="Overdue Food"
        )

        self.make_overdue(overdue)

        sold_out = self.make_listing(
            title="Sold Out Food",
            total_portions=5,
        )

        self.make_reservation(
            sold_out,
            quantity=5,
        )

        self.assertEqual(
            list(get_available_listings()),
            [available],
        )

    def test_catalog_filters(self):
        chicken = self.make_listing(
            title="Chicken Rice",
            dietary_category="HALAL",
            pickup_location="Block A",
            collection_deadline=(
                timezone.now() + timedelta(minutes=20)
            ),
        )

        self.make_listing(
            title="Vegetable Noodles",
            dietary_category="VEGETARIAN",
            pickup_location="Block B",
        )

        filters = [
            {"q": "Chicken"},
            {"dietary_category": "HALAL"},
            {"location": "Block A"},
            {"remaining_time": "30"},
        ]

        for values in filters:
            with self.subTest(filters=values):
                self.assertEqual(
                    list(get_available_listings(values)),
                    [chicken],
                )

    def test_auto_expiry_updates_listing(self):
        listing = self.make_listing()

        self.make_overdue(listing)

        result = expire_overdue_listings()

        listing.refresh_from_db()

        self.assertEqual(
            listing.status,
            FoodListing.Status.EXPIRED,
        )

        self.assertEqual(
            result["expired_listings"],
            1,
        )

    def test_auto_expiry_updates_reservation(self):
        listing = self.make_listing()

        reservation = self.make_reservation(
            listing,
            quantity=5,
        )

        self.make_overdue(listing)

        expire_overdue_listings()

        reservation.refresh_from_db()

        self.assertEqual(
            reservation.status,
            Reservation.Status.EXPIRED,
        )

        self.assertIsNotNone(
            reservation.expired_at
        )

        self.assertTrue(
            Notification.objects.filter(
                user=self.student,
                reservation=reservation,
                notification_type="EXPIRY",
            ).exists()
        )

    def test_expiry_does_not_duplicate_notifications(self):
        listing = self.make_listing()

        self.make_reservation(listing)

        self.make_overdue(listing)

        expire_overdue_listings()

        first_count = Notification.objects.filter(
            listing=listing,
            notification_type="EXPIRY",
        ).count()

        result = expire_overdue_listings()

        second_count = Notification.objects.filter(
            listing=listing,
            notification_type="EXPIRY",
        ).count()

        self.assertEqual(first_count, 2)
        self.assertEqual(second_count, first_count)

        self.assertEqual(
            result["expired_listings"],
            0,
        )

        self.assertEqual(
            result["expired_reservations"],
            0,
        )

    def test_closed_listing_reservation_still_expires(self):
        listing = self.make_listing()

        reservation = self.make_reservation(listing)

        close_listing(self.provider, listing.pk)

        self.make_overdue(listing)

        expire_overdue_listings()

        listing.refresh_from_db()
        reservation.refresh_from_db()

        self.assertEqual(
            listing.status,
            FoodListing.Status.CLOSED,
        )

        self.assertEqual(
            reservation.status,
            Reservation.Status.EXPIRED,
        )

    def test_collected_reservation_does_not_expire(self):
        listing = self.make_listing()

        reservation = self.make_reservation(listing)

        reservation.status = Reservation.Status.COLLECTED
        reservation.collected_at = timezone.now()
        reservation.save()

        self.make_overdue(listing)

        expire_overdue_listings()

        reservation.refresh_from_db()

        self.assertEqual(
            reservation.status,
            Reservation.Status.COLLECTED,
        )

    def test_close_listing_requires_post(self):
        listing = self.make_listing()

        self.client.force_login(self.provider)

        response = self.client.get(
            reverse(
                "listings:close",
                args=[listing.pk],
            )
        )

        self.assertEqual(response.status_code, 405)

    def test_expiry_management_command(self):
        listing = self.make_listing()

        self.make_overdue(listing)

        call_command("expire_listings")

        listing.refresh_from_db()

        self.assertEqual(
            listing.status,
            FoodListing.Status.EXPIRED,
        )
