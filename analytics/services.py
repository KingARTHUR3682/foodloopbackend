from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from listings.models import FoodListing
from reservations.models import Reservation
from reservations.services import (
    ensure_student,
    lock_reservation,
)

from .models import Feedback, Notification


@transaction.atomic
def submit_feedback(user, reservation_id, rating, comment=""):
    ensure_student(user)

    listing, reservation = lock_reservation(
        reservation_id
    )

    if reservation.user_id != user.pk:
        raise PermissionDenied(
            "You do not own this reservation."
        )

    if reservation.status != Reservation.Status.COLLECTED:
        raise ValidationError(
            "Feedback can only be submitted after collection."
        )

    if (
        not isinstance(rating, int)
        or isinstance(rating, bool)
        or not 1 <= rating <= 5
    ):
        raise ValidationError(
            "Rating must be between 1 and 5."
        )

    if Feedback.objects.filter(
        reservation=reservation
    ).exists():
        raise ValidationError(
            "Feedback has already been submitted."
        )

    feedback = Feedback(
        reservation=reservation,
        user=user,
        rating=rating,
        comment=comment.strip(),
    )

    feedback.full_clean()
    feedback.save()

    Notification.objects.create(
        user_id=listing.provider.user_id,
        listing=listing,
        reservation=reservation,
        notification_type=(
            Notification.NotificationType.FEEDBACK
        ),
        message=(
            f"Your food listing '{listing.title}' "
            f"received a rating of {rating}/5."
        ),
    )

    return feedback


def get_notifications(user):
    return Notification.objects.filter(
        user=user
    ).select_related(
        "listing",
        "reservation",
    ).order_by(
        "-created_at",
        "-notification_id",
    )


def mark_notification_read(user, notification_id):
    try:
        notification = Notification.objects.get(
            pk=notification_id
        )

    except Notification.DoesNotExist:
        raise ValidationError(
            "Notification not found."
        )

    if notification.user_id != user.pk:
        raise PermissionDenied(
            "You do not own this notification."
        )

    Notification.objects.filter(
        pk=notification.pk,
        user=user,
    ).update(
        is_read=True
    )


def mark_all_notifications_read(user):
    return Notification.objects.filter(
        user=user,
        is_read=False,
    ).update(
        is_read=True
    )


@transaction.atomic
def send_listing_reminders(listing_id, now):
    listing = (
        FoodListing.objects
        .select_for_update()
        .get(pk=listing_id)
    )

    reminder_limit = now + timedelta(
        minutes=settings.DEADLINE_REMINDER_MINUTES
    )

    if not (
        now < listing.collection_deadline
        <= reminder_limit
    ):
        return 0

    if listing.status == FoodListing.Status.EXPIRED:
        return 0

    reservations = list(
        Reservation.objects
        .select_for_update()
        .filter(
            listing=listing,
            status=Reservation.Status.RESERVED,
            user__account_status=User.AccountStatus.ACTIVE,
        )
        .order_by("reservation_id")
    )

    reservation_ids = [
        reservation.pk
        for reservation in reservations
    ]

    already_notified = set(
        Notification.objects.filter(
            reservation_id__in=reservation_ids,
            notification_type=(
                Notification.NotificationType.REMINDER
            ),
        ).values_list(
            "reservation_id",
            flat=True,
        )
    )

    notifications = []

    deadline = timezone.localtime(
        listing.collection_deadline
    ).strftime(
        "%d %b %Y, %I:%M %p"
    )

    for reservation in reservations:

        if reservation.pk in already_notified:
            continue

        notifications.append(
            Notification(
                user_id=reservation.user_id,
                listing=listing,
                reservation=reservation,
                notification_type=(
                    Notification.NotificationType.REMINDER
                ),
                message=(
                    f"Reminder: collect your food "
                    f"'{listing.title}' before {deadline}."
                ),
            )
        )

    if notifications:
        Notification.objects.bulk_create(
            notifications
        )

    return len(notifications)


def send_deadline_reminders():
    now = timezone.now()

    reminder_limit = now + timedelta(
        minutes=settings.DEADLINE_REMINDER_MINUTES
    )

    listing_ids = list(
        FoodListing.objects.filter(
            collection_deadline__gt=now,
            collection_deadline__lte=reminder_limit,
            reservations__status=(
                Reservation.Status.RESERVED
            ),
        ).exclude(
            status=FoodListing.Status.EXPIRED
        ).order_by(
            "listing_id"
        ).values_list(
            "pk",
            flat=True,
        ).distinct()
    )

    total_sent = 0

    for listing_id in listing_ids:
        total_sent += send_listing_reminders(
            listing_id,
            now,
        )

    return total_sent
