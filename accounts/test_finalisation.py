from django.core.exceptions import PermissionDenied
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import User
from .services import create_coordinator


@override_settings(
    INSTITUTIONAL_EMAIL_DOMAINS=[
        "mmu.edu.my",
        "student.mmu.edu.my",
    ]
)
class AccountFinalisationTests(TestCase):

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

        cls.coordinator = User.objects.create_user(
            email="coordinator@mmu.edu.my",
            full_name="Existing Coordinator",
            password=cls.PASSWORD,
            role=User.Role.COORDINATOR,
            account_status=User.AccountStatus.ACTIVE,
        )

    def coordinator_data(self, **overrides):

        data = {
            "full_name": "New Coordinator",
            "email": "newcoordinator@mmu.edu.my",
            "password": self.PASSWORD,
            "confirm_password": self.PASSWORD,
        }

        data.update(overrides)

        return data

    def test_admin_creates_coordinator(self):

        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("accounts:create_coordinator"),
            self.coordinator_data(),
        )

        self.assertRedirects(
            response,
            reverse("accounts:account_directory"),
        )

        coordinator = User.objects.get(
            email="newcoordinator@mmu.edu.my"
        )

        self.assertEqual(
            coordinator.role,
            User.Role.COORDINATOR,
        )

        self.assertEqual(
            coordinator.account_status,
            User.AccountStatus.ACTIVE,
        )

        self.assertTrue(
            coordinator.check_password(self.PASSWORD)
        )

        self.assertFalse(coordinator.is_superuser)
        self.assertFalse(coordinator.is_staff)

    def test_student_cannot_create_coordinator(self):

        self.client.force_login(self.student)

        response = self.client.post(
            reverse("accounts:create_coordinator"),
            self.coordinator_data(),
        )

        self.assertEqual(response.status_code, 403)

    def test_coordinator_cannot_create_coordinator(self):

        self.client.force_login(self.coordinator)

        response = self.client.post(
            reverse("accounts:create_coordinator"),
            self.coordinator_data(),
        )

        self.assertEqual(response.status_code, 403)

    def test_service_rejects_non_admin(self):

        with self.assertRaises(PermissionDenied):
            create_coordinator(
                self.student,
                self.coordinator_data(),
            )

    def test_external_coordinator_email_rejected(self):

        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("accounts:create_coordinator"),
            self.coordinator_data(
                email="coordinator@gmail.com"
            ),
        )

        self.assertTrue(
            response.context["form"].errors
        )

        self.assertFalse(
            User.objects.filter(
                email="coordinator@gmail.com"
            ).exists()
        )

    def test_duplicate_coordinator_email_rejected(self):

        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("accounts:create_coordinator"),
            self.coordinator_data(
                email=self.coordinator.email
            ),
        )

        self.assertTrue(
            response.context["form"].errors
        )

        self.assertEqual(
            User.objects.filter(
                email=self.coordinator.email
            ).count(),
            1,
        )

    def test_coordinator_password_mismatch_rejected(self):

        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("accounts:create_coordinator"),
            self.coordinator_data(
                confirm_password="IncorrectPassword"
            ),
        )

        self.assertTrue(
            response.context["form"].errors
        )

        self.assertFalse(
            User.objects.filter(
                email="newcoordinator@mmu.edu.my"
            ).exists()
        )

    def test_account_directory_filters(self):

        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("accounts:account_directory"),
            {
                "q": "Existing",
                "role": User.Role.COORDINATOR,
                "status": User.AccountStatus.ACTIVE,
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        accounts = list(
            response.context["page_obj"]
        )

        self.assertEqual(
            accounts,
            [self.coordinator],
        )

    def test_student_cannot_access_account_directory(self):

        self.client.force_login(self.student)

        response = self.client.get(
            reverse("accounts:account_directory")
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_coordinator_has_correct_permissions(self):

        self.client.force_login(self.coordinator)

        reports = self.client.get(
            reverse("analytics:reports")
        )

        manage_users = self.client.get(
            reverse("accounts:manage_users")
        )

        directory = self.client.get(
            reverse("accounts:account_directory")
        )

        self.assertEqual(reports.status_code, 200)
        self.assertEqual(manage_users.status_code, 403)
        self.assertEqual(directory.status_code, 403)
