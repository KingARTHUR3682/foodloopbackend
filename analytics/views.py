from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils import timezone

from accounts.decorators import role_required
from accounts.models import User
from listings.services import get_active_provider
from reservations.models import Reservation

from .forms import FeedbackForm, ReportFilterForm
from .models import (
    Feedback,
    Notification,
    WasteForecastReport,
)
from .services import (
    submit_feedback,
    get_notifications,
    mark_notification_read,
    mark_all_notifications_read,
)
from .reporting import (
    get_provider_leaderboard,
    generate_waste_report,
    generate_demand_forecast,
    save_report_snapshot,
)


ALL_ROLES = (
    User.Role.STUDENT_STAFF,
    User.Role.PROVIDER,
    User.Role.COORDINATOR,
    User.Role.ADMIN,
)


@role_required(User.Role.STUDENT_STAFF)
def submit_feedback_view(request, reservation_id):
    reservation = get_object_or_404(
        Reservation.objects.select_related("listing"),
        pk=reservation_id,
    )

    if reservation.user_id != request.user.pk:
        raise PermissionDenied(
            "You do not own this reservation."
        )

    if reservation.status != Reservation.Status.COLLECTED:
        messages.error(
            request,
            "Feedback is only available after collection.",
        )

        return redirect(
            "reservations:detail",
            reservation_id=reservation.pk,
        )

    if Feedback.objects.filter(
        reservation=reservation
    ).exists():
        messages.error(
            request,
            "Feedback has already been submitted.",
        )

        return redirect(
            "reservations:detail",
            reservation_id=reservation.pk,
        )

    form = FeedbackForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            submit_feedback(
                user=request.user,
                reservation_id=reservation.pk,
                rating=form.cleaned_data["rating"],
                comment=form.cleaned_data["comment"],
            )

        except ValidationError as error:
            form.add_error(None, error)

        else:
            messages.success(
                request,
                "Thank you for your feedback.",
            )

            return redirect(
                "reservations:detail",
                reservation_id=reservation.pk,
            )

    return render(
        request,
        "analytics/feedback_form.html",
        {
            "form": form,
            "reservation": reservation,
        },
    )


@role_required(*ALL_ROLES)
def notifications_view(request):
    notifications = get_notifications(
        request.user
    )

    paginator = Paginator(
        notifications,
        20,
    )

    page = paginator.get_page(
        request.GET.get("page")
    )

    return render(
        request,
        "analytics/notifications.html",
        {
            "notifications": page,
        },
    )


@role_required(*ALL_ROLES)
@require_POST
def mark_read_view(request, notification_id):
    get_object_or_404(
        Notification,
        pk=notification_id,
    )

    mark_notification_read(
        request.user,
        notification_id,
    )

    return redirect(
        "analytics:notifications"
    )


@role_required(*ALL_ROLES)
@require_POST
def mark_all_read_view(request):
    count = mark_all_notifications_read(
        request.user
    )

    messages.success(
        request,
        f"{count} notification(s) marked as read.",
    )

    return redirect(
        "analytics:notifications"
    )


@role_required(User.Role.PROVIDER)
def leaderboard_view(request):
    provider = get_active_provider(
        request.user
    )

    leaderboard = get_provider_leaderboard()

    own_rank = next(
        (
            row["rank"]
            for row in leaderboard
            if row["provider"].pk == provider.pk
        ),
        None,
    )

    return render(
        request,
        "analytics/leaderboard.html",
        {
            "leaderboard": leaderboard,
            "provider": provider,
            "own_rank": own_rank,
        },
    )


def get_saved_reports(user):
    return WasteForecastReport.objects.filter(
        generated_by=user
    ).order_by(
        "-generated_at",
        "-report_id",
    )[:20]


@role_required(
    User.Role.ADMIN,
    User.Role.COORDINATOR,
)
def reports_view(request):
    today = timezone.localdate()

    defaults = {
        "period_start": today - timedelta(days=27),
        "period_end": today,
    }

    if request.method == "POST":
        form = ReportFilterForm(request.POST)

    elif request.GET:
        form = ReportFilterForm(request.GET)

    else:
        form = ReportFilterForm(defaults)

    waste_report = None
    forecast = None

    if form.is_valid():
        start = form.cleaned_data["period_start"]
        end = form.cleaned_data["period_end"]

        waste_report = generate_waste_report(
            start,
            end,
        )

        forecast = generate_demand_forecast()

        if request.method == "POST":
            report = save_report_snapshot(
                request.user,
                start,
                end,
                waste_report,
                forecast,
            )

            messages.success(
                request,
                "Report snapshot saved successfully.",
            )

            return redirect(
                "analytics:report_snapshot",
                report_id=report.pk,
            )

    return render(
        request,
        "analytics/reports.html",
        {
            "form": form,
            "waste_report": waste_report,
            "forecast": forecast,
            "saved_reports": get_saved_reports(
                request.user
            ),
        },
        status=400 if form.errors else 200,
    )


@role_required(
    User.Role.ADMIN,
    User.Role.COORDINATOR,
)
def report_snapshot_view(request, report_id):
    report = get_object_or_404(
        WasteForecastReport,
        pk=report_id,
        generated_by=request.user,
    )

    payload = report.forecast_payload

    form = ReportFilterForm(
        initial={
            "period_start": report.period_start,
            "period_end": report.period_end,
        }
    )

    return render(
        request,
        "analytics/reports.html",
        {
            "form": form,
            "waste_report": payload.get(
                "waste_report"
            ),
            "forecast": payload.get(
                "forecast"
            ),
            "snapshot": report,
            "saved_reports": get_saved_reports(
                request.user
            ),
        },
    )
