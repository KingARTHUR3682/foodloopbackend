from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django.utils import timezone

from accounts.decorators import role_required
from accounts.models import User
from listings.models import FoodListing
from listings.services import get_active_provider

from .forms import ReservationForm, VerificationForm
from .models import Reservation
from .qr_utils import generate_qr_png
from .services import (
    ReservationConflict,
    reserve_food,
    cancel_reservation,
    verify_collection,
)


@role_required(User.Role.STUDENT_STAFF)
@require_POST
def reserve_food_view(request, listing_id):
    listing = get_object_or_404(
        FoodListing,
        pk=listing_id,
    )

    form = ReservationForm(request.POST)

    if not form.is_valid():
        return render(
            request,
            "listings/listing_detail.html",
            {
                "listing": listing,
                "reservation_form": form,
            },
            status=400,
        )

    try:
        reservation = reserve_food(
            user=request.user,
            listing_id=listing_id,
            quantity=form.cleaned_data["quantity"],
        )

    except ReservationConflict as error:
        listing.refresh_from_db()

        form.add_error(None, error)

        return render(
            request,
            "listings/listing_detail.html",
            {
                "listing": listing,
                "reservation_form": form,
            },
            status=409,
        )

    except ValidationError as error:
        form.add_error(None, error)

        return render(
            request,
            "listings/listing_detail.html",
            {
                "listing": listing,
                "reservation_form": form,
            },
            status=400,
        )

    messages.success(
        request,
        "Food reserved successfully.",
    )

    return redirect(
        "reservations:detail",
        reservation_id=reservation.pk,
    )


@role_required(User.Role.STUDENT_STAFF)
def my_reservations_view(request):
    reservations = (
        Reservation.objects
        .select_related(
            "listing",
            "listing__provider",
        )
        .filter(user=request.user)
        .order_by("-reserved_at")
    )

    return render(
        request,
        "reservations/my_reservations.html",
        {"reservations": reservations},
    )


@role_required(User.Role.STUDENT_STAFF)
@never_cache
def reservation_detail_view(request, reservation_id):
    reservation = get_object_or_404(
        Reservation.objects.select_related(
            "listing",
            "listing__provider",
        ),
        pk=reservation_id,
    )

    if reservation.user_id != request.user.pk:
        raise PermissionDenied(
            "You do not own this reservation."
        )

    can_collect = (
        reservation.status == Reservation.Status.RESERVED
        and reservation.listing.collection_deadline > timezone.now()
        and reservation.listing.status != FoodListing.Status.EXPIRED
    )

    return render(
        request,
        "reservations/reservation_detail.html",
        {
            "reservation": reservation,
            "can_collect": can_collect,
        },
    )


@role_required(User.Role.STUDENT_STAFF)
@never_cache
def reservation_qr_view(request, reservation_id):
    reservation = get_object_or_404(
        Reservation.objects.select_related("listing"),
        pk=reservation_id,
    )

    if reservation.user_id != request.user.pk:
        raise PermissionDenied(
            "You do not own this reservation."
        )

    if (
        reservation.status != Reservation.Status.RESERVED
        or reservation.listing.collection_deadline <= timezone.now()
        or reservation.listing.status == FoodListing.Status.EXPIRED
    ):
        return HttpResponse(
            "This QR code is no longer valid.",
            status=409,
        )

    png = generate_qr_png(
        reservation.qr_token
    )

    return HttpResponse(
        png,
        content_type="image/png",
    )


@role_required(User.Role.STUDENT_STAFF)
@require_POST
def cancel_reservation_view(request, reservation_id):
    get_object_or_404(
        Reservation,
        pk=reservation_id,
    )

    try:
        cancel_reservation(
            request.user,
            reservation_id,
        )

        messages.success(
            request,
            "Reservation cancelled successfully.",
        )

    except ValidationError as error:
        messages.error(
            request,
            error.messages[0],
        )

    return redirect(
        "reservations:detail",
        reservation_id=reservation_id,
    )


@role_required(User.Role.PROVIDER)
def provider_reservations_view(request):
    provider = get_active_provider(request.user)

    reservations = (
        Reservation.objects
        .select_related(
            "listing",
            "user",
        )
        .filter(
            listing__provider=provider
        )
        .order_by("-reserved_at")
    )

    return render(
        request,
        "reservations/provider_reservations.html",
        {"reservations": reservations},
    )


@role_required(User.Role.PROVIDER)
def verify_collection_view(request):
    get_active_provider(request.user)

    form = VerificationForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            reservation = verify_collection(
                request.user,
                form.cleaned_data["code"],
            )

        except ValidationError as error:
            form.add_error(None, error)

        else:
            messages.success(
                request,
                f"Collection verified successfully: "
                f"{reservation.portions_reserved} portion(s) "
                f"of {reservation.listing.title}.",
            )

            return redirect(
                "reservations:verify"
            )

    return render(
        request,
        "reservations/verify.html",
        {"form": form},
    )
