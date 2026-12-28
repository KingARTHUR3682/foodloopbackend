from django.urls import path

from . import views


app_name = "reservations"

urlpatterns = [
    path(
        "",
        views.my_reservations_view,
        name="my_reservations",
    ),

    path(
        "reserve/<int:listing_id>/",
        views.reserve_food_view,
        name="reserve",
    ),

    path(
        "<int:reservation_id>/",
        views.reservation_detail_view,
        name="detail",
    ),

    path(
        "<int:reservation_id>/qr/",
        views.reservation_qr_view,
        name="qr",
    ),

    path(
        "<int:reservation_id>/cancel/",
        views.cancel_reservation_view,
        name="cancel",
    ),

    path(
        "provider/",
        views.provider_reservations_view,
        name="provider_reservations",
    ),

    path(
        "verify/",
        views.verify_collection_view,
        name="verify",
    ),
]
