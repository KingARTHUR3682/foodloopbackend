
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class FoodListing(models.Model):

    class DietaryCategory(models.TextChoices):
        HALAL = "HALAL", "Halal"
        NON_HALAL = "NON_HALAL", "Non-Halal"
        VEGETARIAN = "VEGETARIAN", "Vegetarian"
        VEGAN = "VEGAN", "Vegan"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        SOLD_OUT = "SOLD_OUT", "Sold Out"
        EXPIRED = "EXPIRED", "Expired"
        CLOSED = "CLOSED", "Closed"

    listing_id = models.BigAutoField(primary_key=True)

    provider = models.ForeignKey(
        "accounts.FoodProviderProfile",
        on_delete=models.PROTECT,
        related_name="listings",
    )

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    dietary_category = models.CharField(
        max_length=20,
        choices=DietaryCategory.choices,
        db_index=True,
    )

    pickup_location = models.CharField(max_length=255)

    total_portions = models.PositiveIntegerField()
    remaining_portions = models.PositiveIntegerField()

    collection_deadline = models.DateTimeField()

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.AVAILABLE,
    )

    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "food_listing"

        ordering = ["collection_deadline", "listing_id"]

        indexes = [
            models.Index(
                fields=["status", "collection_deadline"],
                name="listing_status_deadline_idx",
            ),
        ]

        constraints = [
            models.CheckConstraint(
                condition=Q(total_portions__gt=0),
                name="listing_total_positive",
            ),
            models.CheckConstraint(
                condition=Q(remaining_portions__gte=0),
                name="listing_remaining_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(
                    remaining_portions__lte=F("total_portions")
                ),
                name="listing_remaining_valid",
            ),
        ]

    @property
    def is_expired(self):
        return self.collection_deadline <= timezone.now()

    @property
    def is_available(self):
        return (
            self.status == self.Status.AVAILABLE
            and self.remaining_portions > 0
            and not self.is_expired
        )

    def __str__(self):
        return self.title
