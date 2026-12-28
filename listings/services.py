from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from accounts.models import User, FoodProviderProfile
from analytics.models import Notification
from reservations.models import Reservation

from .models import FoodListing


EDITABLE_FIELDS = (
    "title",
    "description",
    "dietary_category",
    "pickup_location",
    "total_portions",
    "collection_deadline",
)


def get_active_provider(user):
    if (
        not user.is_authenticated
        or user.role != User.Role.PROVIDER
        or user.account_status != User.AccountStatus.ACTIVE
        or not user.is_active
    ):
        raise PermissionDenied(
            "An approved food provider account is required."
        )

    try:
        profile = FoodProviderProfile.objects.get(user=user)
    except FoodProviderProfile.DoesNotExist:
        raise PermissionDenied(
            "Food provider profile not found."
        )

    if profile.approved_at is None:
        raise PermissionDenied(
            "Your provider application has not been approved."
        )

    return profile


def validate_listing_data(data):
    if data["total_portions"] <= 0:
        raise ValidationError(
            "Total portions must be greater than zero."
        )

    if data["collection_deadline"] <= timezone.now():
        raise ValidationError(
            "Collection deadline must be in the future."
        )


@transaction.atomic
def create_listing(user, data):
    provider = get_active_provider(user)

    validate_listing_data(data)

    listing = FoodListing(
        provider=provider,
        remaining_portions=data["total_portions"],
        status=FoodListing.Status.AVAILABLE,
        **{
            field: data[field]
            for field in EDITABLE_FIELDS
        },
    )

    listing.full_clean()
    listing.save()

    return listing


def lock_owned_listing(user, listing_id):
    provider = get_active_provider(user)

    listing = FoodListing.objects.select_for_update().get(
        pk=listing_id
    )

    if listing.provider_id != provider.pk:
        raise PermissionDenied(
            "You do not own this food listing."
        )

    return listing


def ensure_listing_editable(listing):
    if listing.status in [
        FoodListing.Status.EXPIRED,
        FoodListing.Status.CLOSED,
    ]:
        raise ValidationError(
            "Expired or closed listings cannot be modified."
        )

    if listing.collection_deadline <= timezone.now():
        raise ValidationError(
            "This listing has passed its collection deadline."
        )


@transaction.atomic
def update_listing(user, listing_id, data):
    listing = lock_owned_listing(user, listing_id)

    ensure_listing_editable(listing)
    validate_listing_data(data)

    committed_portions = (
        Reservation.objects.filter(
            listing=listing,
            status__in=[
                Reservation.Status.RESERVED,
                Reservation.Status.COLLECTED,
            ],
        ).aggregate(
            total=Sum("portions_reserved")
        )["total"] or 0
    )

    new_total = data["total_portions"]

    if new_total < committed_portions:
        raise ValidationError(
            f"Total portions cannot be less than "
            f"{committed_portions} reserved or collected portions."
        )

    for field in EDITABLE_FIELDS:
        setattr(listing, field, data[field])

    listing.remaining_portions = (
        new_total - committed_portions
    )

    listing.status = (
        FoodListing.Status.SOLD_OUT
        if listing.remaining_portions == 0
        else FoodListing.Status.AVAILABLE
    )

    listing.full_clean()
    listing.save()

    return listing


@transaction.atomic
def close_listing(user, listing_id):
    listing = lock_owned_listing(user, listing_id)

    ensure_listing_editable(listing)

    listing.status = FoodListing.Status.CLOSED

    listing.save(
        update_fields=["status", "updated_at"]
    )

    return listing


def get_available_listings(filters=None):
    filters = filters or {}

    now = timezone.now()

    listings = (
        FoodListing.objects
        .select_related("provider", "provider__user")
        .filter(
            status=FoodListing.Status.AVAILABLE,
            remaining_portions__gt=0,
            collection_deadline__gt=now,
            provider__user__account_status=(
                User.AccountStatus.ACTIVE
            ),
            provider__approved_at__isnull=False,
        )
    )

    keyword = filters.get("q")

    if keyword:
        listings = listings.filter(
            Q(title__icontains=keyword)
            | Q(description__icontains=keyword)
        )

    dietary_category = filters.get("dietary_category")

    if dietary_category:
        listings = listings.filter(
            dietary_category=dietary_category
        )

    location = filters.get("location")

    if location:
        listings = listings.filter(
            pickup_location__icontains=location
        )

    remaining_time = filters.get("remaining_time")

    if remaining_time:
        deadline_limit = now + timedelta(
            minutes=int(remaining_time)
        )

        listings = listings.filter(
            collection_deadline__lte=deadline_limit
        )

    return listings.order_by(
        "collection_deadline",
        "listing_id",
    )


@transaction.atomic
def expire_single_listing(listing_id, now):
    listing = (
        FoodListing.objects
        .select_for_update()
        .get(pk=listing_id)
    )

    if listing.collection_deadline > now:
        return 0, 0

    listing_expired = 0

    if listing.status in [
        FoodListing.Status.AVAILABLE,
        FoodListing.Status.SOLD_OUT,
    ]:
        listing.status = FoodListing.Status.EXPIRED

        listing.save(
            update_fields=["status", "updated_at"]
        )

        Notification.objects.create(
            user=listing.provider.user,
            listing=listing,
            notification_type=(
                Notification.NotificationType.EXPIRY
            ),
            message=(
                f"Your food listing '{listing.title}' "
                f"has expired."
            ),
        )

        listing_expired = 1

    reservations = list(
        Reservation.objects
        .select_for_update()
        .filter(
            listing=listing,
            status=Reservation.Status.RESERVED,
        )
        .order_by("reservation_id")
    )

    notifications = []

    for reservation in reservations:
        reservation.status = Reservation.Status.EXPIRED
        reservation.expired_at = now

        notifications.append(
            Notification(
                user_id=reservation.user_id,
                listing=listing,
                reservation=reservation,
                notification_type=(
                    Notification.NotificationType.EXPIRY
                ),
                message=(
                    f"Your reservation for '{listing.title}' "
                    f"has expired."
                ),
            )
        )

    if reservations:
        Reservation.objects.bulk_update(
            reservations,
            ["status", "expired_at"],
        )

        Notification.objects.bulk_create(
            notifications
        )

    return listing_expired, len(reservations)


def expire_overdue_listings():
    now = timezone.now()

    listing_ids = list(
        FoodListing.objects.filter(
            collection_deadline__lte=now
        ).filter(
            Q(
                status__in=[
                    FoodListing.Status.AVAILABLE,
                    FoodListing.Status.SOLD_OUT,
                ]
            )
            | Q(
                reservations__status=(
                    Reservation.Status.RESERVED
                )
            )
        ).order_by(
            "listing_id"
        ).values_list(
            "pk", flat=True
        ).distinct()
    )

    expired_listings = 0
    expired_reservations = 0

    for listing_id in listing_ids:
        listing_count, reservation_count = (
            expire_single_listing(listing_id, now)
        )

        expired_listings += listing_count
        expired_reservations += reservation_count

    return {
        "expired_listings": expired_listings,
        "expired_reservations": expired_reservations,
    }
