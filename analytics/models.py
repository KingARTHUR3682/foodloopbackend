
from django.conf import settings
from django.core.validators import (
    MinValueValidator,
    MaxValueValidator,
)
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Feedback(models.Model):

    feedback_id = models.BigAutoField(primary_key=True)

    reservation = models.OneToOneField(
        "reservations.Reservation",
        on_delete=models.PROTECT,
        related_name="feedback",
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="feedbacks",
    )

    rating = models.PositiveSmallIntegerField(
        validators=[
            MinValueValidator(1),
            MaxValueValidator(5),
        ]
    )

    comment = models.TextField(blank=True)

    submitted_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "feedback"

        ordering = ["-submitted_at"]

        constraints = [
            models.CheckConstraint(
                condition=Q(rating__gte=1, rating__lte=5),
                name="feedback_rating_valid",
            ),
        ]

    def __str__(self):
        return f"{self.rating}/5 - {self.user.full_name}"


class ProviderPointLog(models.Model):

    point_log_id = models.BigAutoField(primary_key=True)

    provider = models.ForeignKey(
        "accounts.FoodProviderProfile",
        on_delete=models.PROTECT,
        related_name="point_logs",
    )

    reservation = models.OneToOneField(
        "reservations.Reservation",
        on_delete=models.PROTECT,
        related_name="point_log",
    )

    points_awarded = models.PositiveIntegerField()

    reason = models.CharField(
        max_length=255,
        default="Successful food collection",
    )

    awarded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "provider_point_log"

        ordering = ["-awarded_at"]

        constraints = [
            models.CheckConstraint(
                condition=Q(points_awarded__gt=0),
                name="points_awarded_positive",
            ),
        ]

    def __str__(self):
        return f"{self.provider} +{self.points_awarded} points"


class Notification(models.Model):

    class NotificationType(models.TextChoices):
        BOOKING = "BOOKING", "Booking Confirmation"
        CANCELLATION = "CANCELLATION", "Cancellation"
        REMINDER = "REMINDER", "Collection Reminder"
        EXPIRY = "EXPIRY", "Expiry"
        APPROVAL = "APPROVAL", "Provider Approval"
        REJECTION = "REJECTION", "Provider Rejection"
        COLLECTION = "COLLECTION", "Collection Confirmation"
        FEEDBACK = "FEEDBACK", "Feedback Reminder"
        POINTS = "POINTS", "Points Awarded"

    notification_id = models.BigAutoField(primary_key=True)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="notifications",
    )

    reservation = models.ForeignKey(
        "reservations.Reservation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="notifications",
    )

    listing = models.ForeignKey(
        "listings.FoodListing",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="notifications",
    )

    notification_type = models.CharField(
        max_length=30,
        choices=NotificationType.choices,
    )

    message = models.TextField()

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "notification"

        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["user", "is_read", "created_at"],
                name="notification_user_read_idx",
            ),
        ]

    def __str__(self):
        return f"{self.user.email} - {self.notification_type}"


class WasteForecastReport(models.Model):

    class ReportType(models.TextChoices):
        WASTE = "WASTE", "Waste Report"
        FORECAST = "FORECAST", "Demand Forecast"
        COMBINED = "COMBINED", "Combined Report"

    report_id = models.BigAutoField(primary_key=True)

    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="generated_reports",
    )

    report_type = models.CharField(
        max_length=20,
        choices=ReportType.choices,
        default=ReportType.COMBINED,
    )

    period_start = models.DateField()
    period_end = models.DateField()

    saved_portions = models.PositiveIntegerField(default=0)
    expired_portions = models.PositiveIntegerField(default=0)

    forecast_payload = models.JSONField(
        default=dict,
        blank=True,
    )

    generated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "waste_forecast_report"

        ordering = ["-generated_at"]

        constraints = [
            models.CheckConstraint(
                condition=Q(period_end__gte=F("period_start")),
                name="report_period_valid",
            ),
        ]

    def __str__(self):
        return (
            f"{self.report_type}: "
            f"{self.period_start} to {self.period_end}"
        )
