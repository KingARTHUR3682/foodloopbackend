from django.contrib import admin

from accounts.admin import ReadOnlyAdmin

from .models import Reservation


@admin.register(Reservation)
class ReservationAdmin(ReadOnlyAdmin):

    list_display = (
        "reservation_id",
        "listing",
        "user",
        "portions_reserved",
        "status",
        "reserved_at",
        "collected_at",
    )

    list_filter = (
        "status",
        "reserved_at",
    )

    search_fields = (
        "listing__title",
        "user__email",
    )

    exclude = (
        "qr_token",
        "short_code",
    )

    ordering = ("-reserved_at",)
