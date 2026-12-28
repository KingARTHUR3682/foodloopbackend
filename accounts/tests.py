from django.test import TestCase, override_settings
from django.urls import reverse

from analytics.models import Notification

from .models import User, FoodProviderProfile


@override_settings(
    INSTITUTIONAL_EMAIL_DOMAINS={"student.mmu.edu.my", "mmu.edu.my"}
)
class AccountTests(TestCase):

    PASSWORD = "FoodLoop-Test!2026"

    def setUp(self):
        self.admin = User.objects.create_superuser(
            email="admin@mmu.edu.my",
            full_name="Test Administrator",
            password=self.PASSWORD,
        )

        self.student = User.objects.create_user(
            email="student@mmu.edu.my",
            full_name="Test Student",
            password=self.PASSWORD,
        )

        self.provider = User.objects.create_user(
            email="provider@mmu.edu.my",
            full_name="Test Provider",
            password=self.PASSWORD,
            role=User.Role.PROVIDER,
        )

        FoodProviderProfile.objects.create(
            user=self.provider,
            organization_name="Campus Cafeteria",
            provider_type="CAFETERIA",
            campus_location="Campus Block A",
        )

    def registration_data(self, **overrides):
        data = {
            "full_name": "New Student",
            "email": "new@student.mmu.edu.my",
            "role": User.Role.STUDENT_STAFF,
            "password": self.PASSWORD,
            "confirm_password": self.PASSWORD,
        }

        data.update(overrides)

        return data

    def test_student_registration(self):
        response = self.client.post(
            reverse("accounts:register"),
            self.registration_data(),
        )

        self.assertRedirects(
            response,
            reverse("accounts:login"),
        )

        user = User.objects.get(
            email="new@student.mmu.edu.my"
        )

        self.assertEqual(
            user.account_status,
            User.AccountStatus.ACTIVE,
        )

        self.assertTrue(user.check_password(self.PASSWORD))
        self.assertNotEqual(user.password, self.PASSWORD)

    def test_provider_registration(self):
        response = self.client.post(
            reverse("accounts:register"),
            self.registration_data(
                role=User.Role.PROVIDER,
                organization_name="New Cafeteria",
                provider_type="CAFETERIA",
                campus_location="Block B",
            ),
        )

        self.assertEqual(response.status_code, 302)

        user = User.objects.get(
            email="new@student.mmu.edu.my"
        )

        self.assertEqual(
            user.account_status,
            User.AccountStatus.PENDING,
        )

        self.assertFalse(user.is_active)
        self.assertTrue(
            FoodProviderProfile.objects.filter(
                user=user
            ).exists()
        )

    def test_duplicate_email_rejected(self):
        response = self.client.post(
            reverse("accounts:register"),
            self.registration_data(
                email=self.student.email
            ),
        )

        self.assertContains(
            response,
            "Email already registered.",
        )

    def test_external_email_rejected(self):
        response = self.client.post(
            reverse("accounts:register"),
            self.registration_data(
                email="student@gmail.com"
            ),
        )

        self.assertContains(
            response,
            "Please use an institutional email address.",
        )

    def test_admin_self_registration_rejected(self):
        self.client.post(
            reverse("accounts:register"),
            self.registration_data(
                role=User.Role.ADMIN
            ),
        )

        self.assertFalse(
            User.objects.filter(
                email="new@student.mmu.edu.my"
            ).exists()
        )

    def test_successful_login(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "email": self.student.email,
                "password": self.PASSWORD,
            },
            follow=True,
        )

        self.assertEqual(
            response.redirect_chain,
            [
                (reverse("accounts:dashboard"), 302),
                (reverse("accounts:student_dashboard"), 302),
            ],
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            self.client.session["_auth_user_id"],
            str(self.student.pk),
        )

        self.assertContains(
            response,
            "Student / Staff Dashboard",
        )

    def test_wrong_password_rejected(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "email": self.student.email,
                "password": "incorrect-password",
            },
        )

        self.assertContains(
            response,
            "Invalid email or password.",
        )

    def test_pending_provider_cannot_login(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "email": self.provider.email,
                "password": self.PASSWORD,
            },
        )

        self.assertContains(
            response,
            "Account awaiting administrator approval.",
        )

        self.assertNotIn(
            "_auth_user_id",
            self.client.session,
        )

    def test_student_cannot_access_admin_page(self):
        self.client.force_login(self.student)

        response = self.client.get(
            reverse("accounts:manage_users")
        )

        self.assertEqual(response.status_code, 403)

    def test_student_cannot_approve_provider(self):
        self.client.force_login(self.student)

        response = self.client.post(
            reverse(
                "accounts:review_provider",
                args=[self.provider.pk],
            ),
            {"action": "approve"},
        )

        self.assertEqual(response.status_code, 403)

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.account_status,
            User.AccountStatus.PENDING,
        )

    def test_admin_approves_provider(self):
        self.client.force_login(self.admin)

        self.client.post(
            reverse(
                "accounts:review_provider",
                args=[self.provider.pk],
            ),
            {"action": "approve"},
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.account_status,
            User.AccountStatus.ACTIVE,
        )

        self.assertTrue(self.provider.is_active)

        profile = self.provider.provider_profile

        self.assertEqual(profile.approved_by, self.admin)
        self.assertIsNotNone(profile.approved_at)

        self.assertTrue(
            Notification.objects.filter(
                user=self.provider,
                notification_type="APPROVAL",
            ).exists()
        )

    def test_admin_rejects_provider(self):
        self.client.force_login(self.admin)

        self.client.post(
            reverse(
                "accounts:review_provider",
                args=[self.provider.pk],
            ),
            {"action": "reject"},
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.account_status,
            User.AccountStatus.REJECTED,
        )

        self.assertFalse(self.provider.is_active)

    def test_admin_suspends_student(self):
        self.client.force_login(self.admin)

        self.client.post(
            reverse(
                "accounts:change_status",
                args=[self.student.pk],
            ),
            {"status": "SUSPENDED"},
        )

        self.student.refresh_from_db()

        self.assertEqual(
            self.student.account_status,
            User.AccountStatus.SUSPENDED,
        )

        self.assertFalse(self.student.is_active)

    def test_admin_reactivates_student(self):
        self.student.account_status = User.AccountStatus.SUSPENDED
        self.student.save()

        self.client.force_login(self.admin)

        self.client.post(
            reverse(
                "accounts:change_status",
                args=[self.student.pk],
            ),
            {"status": "ACTIVE"},
        )

        self.student.refresh_from_db()

        self.assertTrue(self.student.is_active)

    def test_pending_provider_cannot_bypass_approval(self):
        self.client.force_login(self.admin)

        self.client.post(
            reverse(
                "accounts:change_status",
                args=[self.provider.pk],
            ),
            {"status": "ACTIVE"},
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.account_status,
            User.AccountStatus.PENDING,
        )

    def test_logout_requires_post(self):
        self.client.force_login(self.student)

        response = self.client.get(
            reverse("accounts:logout")
        )

        self.assertEqual(response.status_code, 405)

        self.client.post(
            reverse("accounts:logout")
        )

        self.assertNotIn(
            "_auth_user_id",
            self.client.session,
        )

    def test_profile_cannot_change_role(self):
        self.client.force_login(self.student)

        self.client.post(
            reverse("accounts:profile"),
            {
                "full_name": "Updated Name",
                "role": "ADMIN",
            },
        )

        self.student.refresh_from_db()

        self.assertEqual(
            self.student.full_name,
            "Updated Name",
        )

        self.assertEqual(
            self.student.role,
            User.Role.STUDENT_STAFF,
        )
