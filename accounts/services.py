from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from analytics.models import Notification

from .models import User, FoodProviderProfile


@transaction.atomic
def register_user(data):
    role = data["role"]

    if role not in [
        User.Role.STUDENT_STAFF,
        User.Role.PROVIDER,
    ]:
        raise ValidationError("Invalid registration role.")

    account_status = (
        User.AccountStatus.PENDING
        if role == User.Role.PROVIDER
        else User.AccountStatus.ACTIVE
    )

    user = User.objects.create_user(
        email=data["email"],
        password=data["password"],
        full_name=data["full_name"],
        role=role,
        account_status=account_status,
    )

    if role == User.Role.PROVIDER:
        FoodProviderProfile.objects.create(
            user=user,
            organization_name=data["organization_name"],
            provider_type=data["provider_type"],
            campus_location=data["campus_location"],
        )

    return user


def ensure_admin(admin):
    if (
        not admin.is_authenticated
        or admin.role != User.Role.ADMIN
        or admin.account_status != User.AccountStatus.ACTIVE
    ):
        raise PermissionDenied("Administrator access required.")


@transaction.atomic
def review_provider(admin, user_id, approve):
    ensure_admin(admin)

    user = User.objects.select_for_update().get(
        pk=user_id,
        role=User.Role.PROVIDER,
    )

    if user.account_status != User.AccountStatus.PENDING:
        raise ValidationError(
            "Only pending provider applications can be reviewed."
        )

    profile = FoodProviderProfile.objects.select_for_update().get(
        user=user
    )

    user.account_status = (
        User.AccountStatus.ACTIVE
        if approve
        else User.AccountStatus.REJECTED
    )

    user.save(
        update_fields=["account_status", "updated_at"]
    )

    profile.approved_by = admin
    profile.approved_at = timezone.now()

    profile.save(
        update_fields=["approved_by", "approved_at"]
    )

    Notification.objects.create(
        user=user,
        notification_type=(
            Notification.NotificationType.APPROVAL
            if approve
            else Notification.NotificationType.REJECTION
        ),
        message=(
            "Your food provider application has been approved."
            if approve
            else "Your food provider application has been rejected."
        ),
    )

    return user


@transaction.atomic
def change_account_status(admin, user_id, new_status):
    ensure_admin(admin)

    user = User.objects.select_for_update().get(pk=user_id)

    if user.pk == admin.pk or user.role == User.Role.ADMIN:
        raise ValidationError(
            "Administrator accounts cannot be changed here."
        )

    allowed_transitions = {
        User.AccountStatus.ACTIVE: [
            User.AccountStatus.SUSPENDED,
        ],
        User.AccountStatus.SUSPENDED: [
            User.AccountStatus.ACTIVE,
        ],
    }

    if new_status not in allowed_transitions.get(
        user.account_status, []
    ):
        raise ValidationError(
            "Invalid account status transition."
        )

    user.account_status = new_status

    user.save(
        update_fields=["account_status", "updated_at"]
    )

    return user
