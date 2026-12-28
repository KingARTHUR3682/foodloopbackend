from django.contrib import admin

from .models import User, FoodProviderProfile


class ReadOnlyAdmin(admin.ModelAdmin):

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(User)
class FoodLoopUserAdmin(ReadOnlyAdmin):

    list_display = (
        "email",
        "full_name",
        "role",
        "account_status",
        "created_at",
    )

    list_filter = (
        "role",
        "account_status",
    )

    search_fields = (
        "email",
        "full_name",
    )

    fields = (
        "user_id",
        "email",
        "full_name",
        "role",
        "account_status",
        "is_active",
        "is_staff",
        "is_superuser",
        "created_at",
        "updated_at",
        "last_login",
    )

    ordering = ("-created_at",)


@admin.register(FoodProviderProfile)
class FoodProviderProfileAdmin(ReadOnlyAdmin):

    list_display = (
        "organization_name",
        "user",
        "provider_type",
        "campus_location",
        "total_points",
        "approved_at",
    )

    search_fields = (
        "organization_name",
        "user__email",
        "campus_location",
    )

    list_filter = ("provider_type",)


admin.site.site_header = "FoodLoop Administration"
admin.site.site_title = "FoodLoop Admin"
admin.site.index_title = "FoodLoop Database Management"
