from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db.models import Q, Sum
from django.utils import timezone

from accounts.models import User, FoodProviderProfile
from listings.models import FoodListing
from reservations.models import Reservation

from .models import WasteForecastReport


WEEKDAYS = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]


def ensure_report_access(user):
    if (
        not user.is_authenticated
        or not user.is_active
        or user.account_status != User.AccountStatus.ACTIVE
        or user.role not in [
            User.Role.ADMIN,
            User.Role.COORDINATOR,
        ]
    ):
        raise PermissionDenied(
            "Report access is restricted to administrators "
            "and coordinators."
        )


def get_provider_leaderboard():
    providers = (
        FoodProviderProfile.objects
        .select_related("user")
        .filter(
            approved_at__isnull=False,
            user__account_status=User.AccountStatus.ACTIVE,
            user__is_active=True,
            user__role=User.Role.PROVIDER,
        )
        .order_by(
            "-total_points",
            "organization_name",
            "provider_id",
        )
    )

    leaderboard = []

    previous_points = None
    current_rank = 0

    for position, provider in enumerate(
        providers,
        start=1,
    ):

        if provider.total_points != previous_points:
            current_rank = position

        leaderboard.append({
            "rank": current_rank,
            "provider": provider,
            "points": provider.total_points,
        })

        previous_points = provider.total_points

    return leaderboard


def local_day_start(date):
    return timezone.make_aware(
        datetime.combine(date, time.min),
        timezone.get_current_timezone(),
    )


def generate_waste_report(period_start, period_end):
    now = timezone.now()

    listings = (
        FoodListing.objects
        .filter(
            collection_deadline__gte=local_day_start(
                period_start
            ),
            collection_deadline__lt=local_day_start(
                period_end + timedelta(days=1)
            ),
            collection_deadline__lte=now,
        )
        .annotate(
            collected_portions=Sum(
                "reservations__portions_reserved",
                filter=Q(
                    reservations__status=(
                        Reservation.Status.COLLECTED
                    )
                ),
            )
        )
    )

    total_portions = 0
    saved_portions = 0
    expired_portions = 0
    listing_count = 0

    for listing in listings:
        collected = listing.collected_portions or 0

        total_portions += listing.total_portions
        saved_portions += collected

        expired_portions += (
            listing.total_portions - collected
        )

        listing_count += 1

    saved_percentage = (
        round(
            saved_portions / total_portions * 100,
            2,
        )
        if total_portions
        else 0
    )

    return {
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "listing_count": listing_count,
        "total_portions": total_portions,
        "saved_portions": saved_portions,
        "expired_portions": expired_portions,
        "saved_percentage": saved_percentage,
    }


def generate_demand_forecast():
    today = timezone.localdate()

    weeks = max(
        1,
        int(settings.FORECAST_WEEKS),
    )

    # Start of the current calendar week.
    current_monday = today - timedelta(
        days=today.weekday()
    )

    # Use complete historical weeks only.
    history_start = current_monday - timedelta(
        weeks=weeks
    )

    history_end = current_monday

    forecast_start = current_monday + timedelta(
        weeks=1
    )

    forecast_end = forecast_start + timedelta(
        days=6
    )

    categories = list(
        FoodListing.DietaryCategory.choices
    )

    historical_listings = (
        FoodListing.objects
        .filter(
            collection_deadline__gte=local_day_start(
                history_start
            ),
            collection_deadline__lt=local_day_start(
                history_end
            ),
        )
        .annotate(
            demand=Sum(
                "reservations__portions_reserved",
                filter=Q(
                    reservations__status__in=[
                        Reservation.Status.RESERVED,
                        Reservation.Status.COLLECTED,
                        Reservation.Status.EXPIRED,
                    ]
                ),
            )
        )
    )

    totals = {
        category: [0] * 7
        for category, label in categories
    }

    observed_weeks = {
        category: [set() for _ in range(7)]
        for category, label in categories
    }

    historical_listing_count = 0

    for listing in historical_listings:

        if listing.dietary_category not in totals:
            continue

        local_deadline = timezone.localtime(
            listing.collection_deadline
        ).date()

        weekday = local_deadline.weekday()

        week_start = local_deadline - timedelta(
            days=weekday
        )

        category = listing.dietary_category

        totals[category][weekday] += (
            listing.demand or 0
        )

        observed_weeks[category][weekday].add(
            week_start
        )

        historical_listing_count += 1

    datasets = []
    coverage = {}

    for category, label in categories:

        values = []

        coverage[category] = [
            len(observed_weeks[category][weekday])
            for weekday in range(7)
        ]

        for weekday in range(7):

            # No historical supply means demand is unknown.
            if not observed_weeks[category][weekday]:
                values.append(None)

            else:
                values.append(
                    round(
                        totals[category][weekday] / weeks,
                        2,
                    )
                )

        datasets.append({
            "label": str(label),
            "data": values,
        })

    sparse_data = any(
        count < weeks
        for counts in coverage.values()
        for count in counts
    )

    return {
        "history_start": history_start.isoformat(),
        "history_end": (
            history_end - timedelta(days=1)
        ).isoformat(),
        "forecast_start": forecast_start.isoformat(),
        "forecast_end": forecast_end.isoformat(),
        "weeks": weeks,
        "historical_listing_count": (
            historical_listing_count
        ),
        "sparse_data": sparse_data,
        "coverage": coverage,
        "labels": WEEKDAYS,
        "datasets": datasets,
    }


def save_report_snapshot(
    user,
    period_start,
    period_end,
    waste_report,
    forecast,
):
    ensure_report_access(user)

    return WasteForecastReport.objects.create(
        generated_by=user,
        report_type=(
            WasteForecastReport.ReportType.COMBINED
        ),
        period_start=period_start,
        period_end=period_end,
        saved_portions=waste_report["saved_portions"],
        expired_portions=waste_report["expired_portions"],
        forecast_payload={
            "waste_report": waste_report,
            "forecast": forecast,
        },
    )
