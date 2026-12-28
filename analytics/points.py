from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F

from accounts.models import FoodProviderProfile
from analytics.models import ProviderPointLog, Notification
from reservations.models import Reservation


@transaction.atomic
def award_collection_points(reservation):
    reservation = (
        Reservation.objects
        .select_for_update()
        .get(pk=reservation.pk)
    )

    if reservation.status != Reservation.Status.COLLECTED:
        raise ValidationError(
            "Points can only be awarded for collected food."
        )

    provider_id = reservation.listing.provider_id

    points = (
        reservation.portions_reserved
        * settings.POINTS_PER_PORTION
    )

    point_log, created = ProviderPointLog.objects.get_or_create(
        reservation=reservation,
        defaults={
            "provider_id": provider_id,
            "points_awarded": points,
            "reason": "Successful food collection",
        },
    )

    if not created:
        return point_log, False

    FoodProviderProfile.objects.filter(
        pk=provider_id
    ).update(
        total_points=F("total_points") + points
    )

    provider = FoodProviderProfile.objects.get(
        pk=provider_id
    )

    Notification.objects.create(
        user_id=provider.user_id,
        reservation=reservation,
        listing_id=reservation.listing_id,
        notification_type=(
            Notification.NotificationType.POINTS
        ),
        message=(
            f"You earned {points} sustainability points "
            f"for a successful food collection."
        ),
    )

    return point_log, True
