import uuid

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from analytics.models import Notification
from analytics.points import award_collection_points
from listings.models import FoodListing
from listings.services import get_active_provider

from .models import Reservation


class ReservationConflict(ValidationError):
    pass


def ensure_student(user):
    if (
        not user.is_authenticated
        or not user.is_active
        or user.role != User.Role.STUDENT_STAFF
        or user.account_status != User.AccountStatus.ACTIVE
    ):
        raise PermissionDenied(
            "An active student or staff account is required."
        )


@transaction.atomic
def reserve_food(user, listing_id, quantity):
    ensure_student(user)

    if (
        not isinstance(quantity, int)
        or isinstance(quantity, bool)
        or quantity <= 0
    ):
        raise ValidationError(
            "Reservation quantity must be a positive integer."
        )

    # Always lock the listing first.
    listing = (
        FoodListing.objects
        .select_for_update()
        .get(pk=listing_id)
    )

    now = timezone.now()

    if listing.collection_deadline <= now:
        raise ReservationConflict(
            "This food listing has expired."
        )

    if listing.status != FoodListing.Status.AVAILABLE:
        raise ReservationConflict(
            "This food listing is no longer available."
        )

    provider = listing.provider

    if (
        provider.approved_at is None
        or not provider.user.is_active
        or provider.user.account_status != User.AccountStatus.ACTIVE
        or provider.user.role != User.Role.PROVIDER
    ):
        raise ReservationConflict(
            "This food provider is currently unavailable."
        )

    if listing.remaining_portions < quantity:
        raise ReservationConflict(
            "Insufficient food portions available."
        )

    # Retry rare QR token or short-code collisions.
    reservation = None

    for attempt in range(5):
        try:
            with transaction.atomic():
                reservation = Reservation.objects.create(
                    listing=listing,
                    user=user,
                    portions_reserved=quantity,
                )

            break

        except IntegrityError as error:
            mysql_error_code = error.args[0]

            if mysql_error_code != 1062 or attempt == 4:
                raise

    listing.remaining_portions -= quantity

    if listing.remaining_portions == 0:
        listing.status = FoodListing.Status.SOLD_OUT

    listing.save(
        update_fields=[
            "remaining_portions",
            "status",
            "updated_at",
        ]
    )

    Notification.objects.create(
        user=user,
        listing=listing,
        reservation=reservation,
        notification_type=(
            Notification.NotificationType.BOOKING
        ),
        message=(
            f"Reservation confirmed: {quantity} portion(s) "
            f"of '{listing.title}'."
        ),
    )

    return reservation


def lock_reservation(reservation_id):
    reference = Reservation.objects.only(
        "listing_id"
    ).get(pk=reservation_id)

    # Lock order: FoodListing -> Reservation.
    listing = FoodListing.objects.select_for_update().get(
        pk=reference.listing_id
    )

    reservation = Reservation.objects.select_for_update().get(
        pk=reservation_id,
        listing_id=listing.pk,
    )

    return listing, reservation


@transaction.atomic
def cancel_reservation(user, reservation_id):
    ensure_student(user)

    listing, reservation = lock_reservation(
        reservation_id
    )

    if reservation.user_id != user.pk:
        raise PermissionDenied(
            "You do not own this reservation."
        )

    if reservation.status != Reservation.Status.RESERVED:
        raise ValidationError(
            "Only active reservations can be cancelled."
        )

    now = timezone.now()

    if (
        listing.collection_deadline <= now
        or listing.status == FoodListing.Status.EXPIRED
    ):
        raise ValidationError(
            "The collection deadline has passed."
        )

    reservation.status = Reservation.Status.CANCELLED
    reservation.cancelled_at = now

    reservation.save(
        update_fields=[
            "status",
            "cancelled_at",
        ]
    )

    listing.remaining_portions += (
        reservation.portions_reserved
    )

    # A manually closed listing must stay closed.
    if listing.status == FoodListing.Status.SOLD_OUT:
        listing.status = FoodListing.Status.AVAILABLE

    listing.save(
        update_fields=[
            "remaining_portions",
            "status",
            "updated_at",
        ]
    )

    Notification.objects.create(
        user=user,
        listing=listing,
        reservation=reservation,
        notification_type=(
            Notification.NotificationType.CANCELLATION
        ),
        message=(
            f"Your reservation for '{listing.title}' "
            f"has been cancelled."
        ),
    )

    return reservation


def find_reservation_by_code(code):
    code = code.strip()

    query = Q(short_code=code.upper())

    try:
        token = uuid.UUID(code)
    except (ValueError, AttributeError):
        pass
    else:
        query |= Q(qr_token=token)

    try:
        return Reservation.objects.only(
            "reservation_id"
        ).get(query)

    except Reservation.DoesNotExist:
        raise ValidationError(
            "Invalid QR token or manual backup code."
        )


@transaction.atomic
def verify_collection(user, code):
    provider = get_active_provider(user)

    reference = find_reservation_by_code(code)

    listing, reservation = lock_reservation(
        reference.pk
    )

    if listing.provider_id != provider.pk:
        raise PermissionDenied(
            "This reservation belongs to another food provider."
        )

    if reservation.status == Reservation.Status.COLLECTED:
        raise ValidationError(
            "QR code already redeemed."
        )

    if reservation.status != Reservation.Status.RESERVED:
        raise ValidationError(
            "This reservation is no longer valid."
        )

    now = timezone.now()

    if (
        listing.collection_deadline <= now
        or listing.status == FoodListing.Status.EXPIRED
    ):
        raise ValidationError(
            "The collection deadline has passed."
        )

    if (
        not reservation.user.is_active
        or reservation.user.account_status
        != User.AccountStatus.ACTIVE
    ):
        raise ValidationError(
            "The reservation owner's account is inactive."
        )

    reservation.status = Reservation.Status.COLLECTED
    reservation.collected_at = now

    reservation.save(
        update_fields=[
            "status",
            "collected_at",
        ]
    )

    point_log, created = award_collection_points(
        reservation
    )

    Notification.objects.create(
        user_id=reservation.user_id,
        listing=listing,
        reservation=reservation,
        notification_type=(
            Notification.NotificationType.COLLECTION
        ),
        message=(
            f"Collection confirmed for '{listing.title}'. "
            "Thank you for reducing food waste!"
        ),
    )

    Notification.objects.create(
        user_id=reservation.user_id,
        listing=listing,
        reservation=reservation,
        notification_type=(
            Notification.NotificationType.FEEDBACK
        ),
        message=(
            f"You can now rate your collected meal "
            f"'{listing.title}'."
        ),
    )

    return reservation
