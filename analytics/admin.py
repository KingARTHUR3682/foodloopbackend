from django.contrib import admin

from accounts.admin import ReadOnlyAdmin

from .models import (
    Feedback,
    Notification,
    ProviderPointLog,
    WasteForecastReport,
)


@admin.register(Feedback)
class FeedbackAdmin(ReadOnlyAdmin):

    list_display = (
        "feedback_id",
        "reservation",
        "user",
        "rating",
        "submitted_at",
    )

    list_filter = (
        "rating",
        "submitted_at",
    )


@admin.register(Notification)
class NotificationAdmin(ReadOnlyAdmin):

    list_display = (
        "notification_id",
        "user",
        "notification_type",
        "is_read",
        "created_at",
    )

    list_filter = (
        "notification_type",
        "is_read",
    )

    search_fields = (
        "user__email",
        "message",
    )


@admin.register(ProviderPointLog)
class ProviderPointLogAdmin(ReadOnlyAdmin):

    list_display = (
        "point_log_id",
        "provider",
        "reservation",
        "points_awarded",
        "awarded_at",
    )

    list_filter = (
        "awarded_at",
    )


@admin.register(WasteForecastReport)
class WasteForecastReportAdmin(ReadOnlyAdmin):

    list_display = (
        "report_id",
        "generated_by",
        "report_type",
        "period_start",
        "period_end",
        "saved_portions",
        "expired_portions",
        "generated_at",
    )

    list_filter = (
        "report_type",
        "generated_at",
    )
