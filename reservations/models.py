
import secrets
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


def generate_short_code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

    first = "".join(
        secrets.choice(alphabet) for _ in range(4)
    )

    second = "".join(
        secrets.choice(alphabet) for _ in range(4)
    )

    return f"FL-{first}-{second}"


class Reservation(models.Model):

    class Status(models.TextChoices):
        RESERVED = "RESERVED", "Reserved"
        COLLECTED = "COLLECTED", "Collected"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"

    reservation_id = models.BigAutoField(primary_key=True)

    listing = models.ForeignKey(
        "listings.FoodListing",
        on_delete=models.PROTECT,
        related_name="reservations",
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reservations",
    )

    portions_reserved = models.PositiveIntegerField()

    qr_token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    short_code = models.CharField(
        max_length=12,
        default=generate_short_code,
        unique=True,
        editable=False,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.RESERVED,
        db_index=True,
    )

    reserved_at = models.DateTimeField(default=timezone.now)

    collected_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    cancelled_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    expired_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "reservation"

        ordering = ["-reserved_at"]

        indexes = [
            models.Index(
                fields=["listing", "status"],
                name="reservation_listing_status_idx",
            ),
            models.Index(
                fields=["user", "status"],
                name="reservation_user_status_idx",
            ),
            models.Index(
                fields=["reserved_at"],
                name="reservation_date_idx",
            ),
        ]

        constraints = [
            models.CheckConstraint(
                condition=Q(portions_reserved__gt=0),
                name="reservation_portions_positive",
            ),
        ]

    def __str__(self):
        return f"{self.short_code} - {self.status}"
