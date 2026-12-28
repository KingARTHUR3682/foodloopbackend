from django.urls import path

from . import views


app_name = "listings"

urlpatterns = [
    path(
        "",
        views.catalog_view,
        name="catalog",
    ),
    path(
        "provider/",
        views.provider_listings_view,
        name="provider_listings",
    ),
    path(
        "create/",
        views.create_listing_view,
        name="create",
    ),
    path(
        "<int:listing_id>/",
        views.listing_detail_view,
        name="detail",
    ),
    path(
        "<int:listing_id>/edit/",
        views.edit_listing_view,
        name="edit",
    ),
    path(
        "<int:listing_id>/close/",
        views.close_listing_view,
        name="close",
    ),
]
