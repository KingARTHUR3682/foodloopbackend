
from django.contrib.auth.models import (
    AbstractUser,
    BaseUserManager,
)
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")

        email = self.normalize_email(email).lower()

        if extra_fields.get("role") == "PROVIDER":
            extra_fields.setdefault("account_status", "PENDING")

        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)

        return user

    def create_superuser(
        self, email, password=None, **extra_fields
    ):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", "ADMIN")
        extra_fields.setdefault("account_status", "ACTIVE")

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError(
                "Superuser must have is_superuser=True."
            )

        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):

    class Role(models.TextChoices):
        STUDENT_STAFF = "STUDENT_STAFF", "Student / Staff"
        PROVIDER = "PROVIDER", "Food Provider"
        COORDINATOR = "COORDINATOR", "Coordinator"
        ADMIN = "ADMIN", "Administrator"

    class AccountStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACTIVE = "ACTIVE", "Active"
        REJECTED = "REJECTED", "Rejected"
        SUSPENDED = "SUSPENDED", "Suspended"

    username = None
    first_name = None
    last_name = None
    date_joined = None

    user_id = models.BigAutoField(primary_key=True)

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT_STAFF,
        db_index=True,
    )

    account_status = models.CharField(
        max_length=20,
        choices=AccountStatus.choices,
        default=AccountStatus.ACTIVE,
        db_index=True,
    )

    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    objects = UserManager()

    class Meta:
        db_table = "user"

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        self.is_active = (
            self.account_status == self.AccountStatus.ACTIVE
        )

        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = set(update_fields) | {
                "is_active"
            }

        super().save(*args, **kwargs)

    def get_full_name(self):
        return self.full_name

    def get_short_name(self):
        return self.full_name.split()[0] if self.full_name else self.email

    def __str__(self):
        return f"{self.full_name} ({self.email})"


class FoodProviderProfile(models.Model):

    class ProviderType(models.TextChoices):
        CAFETERIA = "CAFETERIA", "Cafeteria"
        RESTAURANT = "RESTAURANT", "Restaurant"
        EVENT_ORGANIZER = "EVENT_ORGANIZER", "Event Organizer"
        OTHER = "OTHER", "Other"

    provider_id = models.BigAutoField(primary_key=True)

    user = models.OneToOneField(
        User,
        on_delete=models.PROTECT,
        related_name="provider_profile",
    )

    organization_name = models.CharField(max_length=200)

    provider_type = models.CharField(
        max_length=30,
        choices=ProviderType.choices,
    )

    campus_location = models.CharField(max_length=255)

    approved_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="approved_providers",
    )

    approved_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    total_points = models.PositiveIntegerField(
        default=0,
        db_index=True,
    )

    class Meta:
        db_table = "food_provider_profile"
        ordering = ["-total_points", "provider_id"]

    def __str__(self):
        return self.organization_name
