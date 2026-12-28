from django.contrib import admin

from accounts.admin import ReadOnlyAdmin

from .models import FoodListing


@admin.register(FoodListing)
class FoodListingAdmin(ReadOnlyAdmin):

    list_display = (
        "title",
        "provider",
        "dietary_category",
        "total_portions",
        "remaining_portions",
        "status",
        "collection_deadline",
    )

    list_filter = (
        "status",
        "dietary_category",
    )

    search_fields = (
        "title",
        "provider__organization_name",
        "pickup_location",
    )

    ordering = ("-created_at",)
