from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User

from .forms import FoodListingForm, CatalogFilterForm
from .models import FoodListing
from .services import (
    get_active_provider,
    create_listing,
    update_listing,
    close_listing,
    get_available_listings,
)


@role_required(User.Role.STUDENT_STAFF)
def catalog_view(request):
    form = CatalogFilterForm(request.GET)

    listings = get_available_listings(
        form.cleaned_data if form.is_valid() else {}
    )

    return render(
        request,
        "listings/catalog.html",
        {
            "form": form,
            "listings": listings,
        },
    )


@role_required(User.Role.PROVIDER)
def provider_listings_view(request):
    provider = get_active_provider(request.user)

    listings = FoodListing.objects.filter(
        provider=provider
    ).order_by("-created_at")

    return render(
        request,
        "listings/provider_listings.html",
        {"listings": listings},
    )


@role_required(User.Role.PROVIDER)
def create_listing_view(request):
    get_active_provider(request.user)

    form = FoodListingForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            create_listing(
                request.user,
                form.cleaned_data,
            )

        except ValidationError as error:
            form.add_error(None, error)

        else:
            messages.success(
                request,
                "Food listing published successfully.",
            )

            return redirect(
                "listings:provider_listings"
            )

    return render(
        request,
        "listings/listing_form.html",
        {
            "form": form,
            "page_title": "Publish Food Listing",
        },
    )


@role_required(User.Role.PROVIDER)
def edit_listing_view(request, listing_id):
    provider = get_active_provider(request.user)

    listing = get_object_or_404(
        FoodListing,
        pk=listing_id,
    )

    if listing.provider_id != provider.pk:
        raise PermissionDenied(
            "You do not own this food listing."
        )

    if listing.status in [
        FoodListing.Status.CLOSED,
        FoodListing.Status.EXPIRED,
    ] or listing.is_expired:
        messages.error(
            request,
            "This listing can no longer be edited.",
        )

        return redirect(
            "listings:provider_listings"
        )

    form = FoodListingForm(
        request.POST or None,
        instance=listing,
    )

    if request.method == "POST" and form.is_valid():
        try:
            update_listing(
                request.user,
                listing_id,
                form.cleaned_data,
            )

        except ValidationError as error:
            form.add_error(None, error)

        else:
            messages.success(
                request,
                "Food listing updated successfully.",
            )

            return redirect(
                "listings:provider_listings"
            )

    return render(
        request,
        "listings/listing_form.html",
        {
            "form": form,
            "listing": listing,
            "page_title": "Edit Food Listing",
        },
    )


@role_required(User.Role.PROVIDER)
@require_POST
def close_listing_view(request, listing_id):
    get_object_or_404(
        FoodListing,
        pk=listing_id,
    )

    try:
        close_listing(
            request.user,
            listing_id,
        )

        messages.success(
            request,
            "Food listing closed successfully.",
        )

    except ValidationError as error:
        messages.error(
            request,
            error.messages[0],
        )

    return redirect(
        "listings:provider_listings"
    )


@role_required(
    User.Role.STUDENT_STAFF,
    User.Role.PROVIDER,
)
def listing_detail_view(request, listing_id):
    listing = get_object_or_404(
        FoodListing.objects.select_related("provider"),
        pk=listing_id,
    )

    if request.user.role == User.Role.PROVIDER:
        provider = get_active_provider(request.user)

        if listing.provider_id != provider.pk:
            raise PermissionDenied(
                "You do not own this food listing."
            )

    else:
        listing = get_object_or_404(
            get_available_listings(),
            pk=listing_id,
        )

    return render(
        request,
        "listings/listing_detail.html",
        {"listing": listing},
    )
