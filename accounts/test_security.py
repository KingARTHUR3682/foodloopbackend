from datetime import timedelta

from django.conf import settings
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User, FoodProviderProfile
from analytics.models import Notification
from listings.models import FoodListing
from listings.services import create_listing
from reservations.models import Reservation
from reservations.services import reserve_food


class SecurityTests(TestCase):

    PASSWORD = "FoodLoop-Security!2026"

    @classmethod
    def setUpTestData(cls):

        cls.admin = User.objects.create_superuser(
            email="admin@mmu.edu.my",
            full_name="Security Test Admin",
            password=cls.PASSWORD,
        )

        cls.student = User.objects.create_user(
            email="student@student.mmu.edu.my",
            full_name="Security Test Student",
            password=cls.PASSWORD,
        )

        cls.other_student = User.objects.create_user(
            email="other@student.mmu.edu.my",
            full_name="Other Student",
            password=cls.PASSWORD,
        )

        cls.provider = User.objects.create_user(
            email="provider@mmu.edu.my",
            full_name="Security Test Provider",
            password=cls.PASSWORD,
            role=User.Role.PROVIDER,
            account_status=User.AccountStatus.ACTIVE,
        )

        cls.profile = FoodProviderProfile.objects.create(
            user=cls.provider,
            organization_name="Security Test Cafeteria",
            provider_type="CAFETERIA",
            campus_location="Block A",
            approved_by=cls.admin,
            approved_at=timezone.now(),
        )

        cls.coordinator = User.objects.create_user(
            email="coordinator@mmu.edu.my",
            full_name="Security Test Coordinator",
            password=cls.PASSWORD,
            role=User.Role.COORDINATOR,
            account_status=User.AccountStatus.ACTIVE,
        )

        cls.listing = create_listing(
            cls.provider,
            {
                "title": "Security Test Food",
                "description": "Security test fixture",
                "dietary_category": "HALAL",
                "pickup_location": "Block A",
                "total_portions": 10,
                "collection_deadline": (
                    timezone.now() + timedelta(hours=2)
                ),
            },
        )

        cls.reservation = reserve_food(
            cls.student,
            cls.listing.pk,
            3,
        )

    def setUp(self):

        self.secure_client = Client(
            enforce_csrf_checks=True
        )

    def get_csrf_token(self, url):

        response = self.secure_client.get(url)

        self.assertEqual(
            response.status_code,
            200,
        )

        return self.secure_client.cookies[
            settings.CSRF_COOKIE_NAME
        ].value

    # --------------------------------
    # Authentication
    # --------------------------------

    def test_anonymous_users_cannot_access_private_pages(self):

        urls = [
            reverse("accounts:profile"),
            reverse("listings:catalog"),
            reverse("listings:provider_listings"),
            reverse("reservations:my_reservations"),
            reverse("reservations:verify"),
            reverse("analytics:notifications"),
            reverse("analytics:reports"),
            reverse("accounts:account_directory"),
        ]

        for url in urls:

            with self.subTest(url=url):

                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    302,
                )

                self.assertTrue(
                    response.url.startswith(
                        reverse("accounts:login")
                    )
                )

    def test_suspended_user_loses_session_access(self):

        self.client.force_login(self.student)

        self.student.account_status = (
            User.AccountStatus.SUSPENDED
        )

        self.student.save()

        response = self.client.get(
            reverse("reservations:my_reservations")
        )

        self.assertIn(
            response.status_code,
            [302, 403],
        )

    # --------------------------------
    # CSRF Protection
    # --------------------------------

    def test_login_without_csrf_rejected(self):

        response = self.secure_client.post(
            reverse("accounts:login"),
            {
                "email": self.student.email,
                "password": self.PASSWORD,
            },
        )

        self.assertEqual(response.status_code, 403)

        self.assertNotIn(
            "_auth_user_id",
            self.secure_client.session,
        )

    def test_registration_without_csrf_rejected(self):

        response = self.secure_client.post(
            reverse("accounts:register"),
            {
                "full_name": "Invalid Registration",
                "email": "new@student.mmu.edu.my",
                "password": self.PASSWORD,
                "confirm_password": self.PASSWORD,
                "role": User.Role.STUDENT_STAFF,
            },
        )

        self.assertEqual(response.status_code, 403)

        self.assertFalse(
            User.objects.filter(
                email="new@student.mmu.edu.my"
            ).exists()
        )

    def test_reservation_without_csrf_rejected(self):

        self.secure_client.force_login(self.student)

        response = self.secure_client.post(
            reverse(
                "reservations:reserve",
                args=[self.listing.pk],
            ),
            {"quantity": 2},
        )

        self.assertEqual(response.status_code, 403)

        self.listing.refresh_from_db()

        self.assertEqual(
            self.listing.remaining_portions,
            7,
        )

    def test_reservation_with_valid_csrf_accepted(self):

        self.secure_client.force_login(self.student)

        token = self.get_csrf_token(
            reverse(
                "listings:detail",
                args=[self.listing.pk],
            )
        )

        response = self.secure_client.post(
            reverse(
                "reservations:reserve",
                args=[self.listing.pk],
            ),
            {
                "quantity": 2,
                "csrfmiddlewaretoken": token,
            },
        )

        self.assertEqual(response.status_code, 302)

        self.listing.refresh_from_db()

        self.assertEqual(
            self.listing.remaining_portions,
            5,
        )

    def test_cancellation_without_csrf_rejected(self):

        self.secure_client.force_login(self.student)

        response = self.secure_client.post(
            reverse(
                "reservations:cancel",
                args=[self.reservation.pk],
            )
        )

        self.assertEqual(response.status_code, 403)

        self.reservation.refresh_from_db()

        self.assertEqual(
            self.reservation.status,
            Reservation.Status.RESERVED,
        )

    def test_collection_without_csrf_rejected(self):

        self.secure_client.force_login(self.provider)

        response = self.secure_client.post(
            reverse("reservations:verify"),
            {
                "code": self.reservation.short_code,
            },
        )

        self.assertEqual(response.status_code, 403)

        self.reservation.refresh_from_db()
        self.profile.refresh_from_db()

        self.assertEqual(
            self.reservation.status,
            Reservation.Status.RESERVED,
        )

        self.assertEqual(
            self.profile.total_points,
            0,
        )

    def test_close_listing_without_csrf_rejected(self):

        self.secure_client.force_login(self.provider)

        response = self.secure_client.post(
            reverse(
                "listings:close",
                args=[self.listing.pk],
            )
        )

        self.assertEqual(response.status_code, 403)

        self.listing.refresh_from_db()

        self.assertEqual(
            self.listing.status,
            FoodListing.Status.AVAILABLE,
        )

    def test_coordinator_creation_without_csrf_rejected(self):

        self.secure_client.force_login(self.admin)

        response = self.secure_client.post(
            reverse("accounts:create_coordinator"),
            {
                "email": "newcoordinator@mmu.edu.my",
                "full_name": "New Coordinator",
                "password": self.PASSWORD,
                "confirm_password": self.PASSWORD,
            },
        )

        self.assertEqual(response.status_code, 403)

        self.assertFalse(
            User.objects.filter(
                email="newcoordinator@mmu.edu.my"
            ).exists()
        )

    def test_logout_without_csrf_rejected(self):

        self.secure_client.force_login(self.student)

        response = self.secure_client.post(
            reverse("accounts:logout")
        )

        self.assertEqual(response.status_code, 403)

        self.assertIn(
            "_auth_user_id",
            self.secure_client.session,
        )

    # --------------------------------
    # Ownership and RBAC
    # --------------------------------

    def test_other_student_cannot_view_reservation(self):

        self.client.force_login(self.other_student)

        response = self.client.get(
            reverse(
                "reservations:detail",
                args=[self.reservation.pk],
            )
        )

        self.assertEqual(response.status_code, 403)

    def test_other_student_cannot_cancel_reservation(self):

        self.client.force_login(self.other_student)

        response = self.client.post(
            reverse(
                "reservations:cancel",
                args=[self.reservation.pk],
            )
        )

        self.assertEqual(response.status_code, 403)

        self.reservation.refresh_from_db()

        self.assertEqual(
            self.reservation.status,
            Reservation.Status.RESERVED,
        )

    def test_other_user_cannot_modify_notification(self):

        notification = Notification.objects.create(
            user=self.student,
            notification_type="BOOKING",
            message="Private test notification",
        )

        self.client.force_login(self.other_student)

        response = self.client.post(
            reverse(
                "analytics:mark_read",
                args=[notification.pk],
            )
        )

        self.assertEqual(response.status_code, 403)

        notification.refresh_from_db()

        self.assertFalse(notification.is_read)

    def test_coordinator_cannot_manage_users(self):

        self.client.force_login(self.coordinator)

        response = self.client.get(
            reverse("accounts:manage_users")
        )

        self.assertEqual(response.status_code, 403)

    # --------------------------------
    # Input Validation and XSS
    # --------------------------------

    def test_negative_quantity_does_not_modify_stock(self):

        self.client.force_login(self.student)

        response = self.client.post(
            reverse(
                "reservations:reserve",
                args=[self.listing.pk],
            ),
            {"quantity": -100},
        )

        self.assertEqual(response.status_code, 400)

        self.listing.refresh_from_db()

        self.assertEqual(
            self.listing.remaining_portions,
            7,
        )

    def test_listing_title_is_html_escaped(self):

        FoodListing.objects.filter(
            pk=self.listing.pk
        ).update(
            title="<script>alert(1)</script>"
        )

        self.client.force_login(self.student)

        response = self.client.get(
            reverse(
                "listings:detail",
                args=[self.listing.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertNotContains(
            response,
            "<script>alert(1)</script>",
        )

        self.assertContains(
            response,
            "&lt;script&gt;alert(1)&lt;/script&gt;",
        )
