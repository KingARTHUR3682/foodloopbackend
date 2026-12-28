from django.urls import path

from . import views


app_name = "analytics"

urlpatterns = [
    path(
        "feedback/<int:reservation_id>/",
        views.submit_feedback_view,
        name="feedback",
    ),

    path(
        "notifications/",
        views.notifications_view,
        name="notifications",
    ),

    path(
        "notifications/<int:notification_id>/read/",
        views.mark_read_view,
        name="mark_read",
    ),

    path(
        "notifications/read-all/",
        views.mark_all_read_view,
        name="mark_all_read",
    ),

    path(
        "leaderboard/",
        views.leaderboard_view,
        name="leaderboard",
    ),

    path(
        "reports/",
        views.reports_view,
        name="reports",
    ),

    path(
        "reports/<int:report_id>/",
        views.report_snapshot_view,
        name="report_snapshot",
    ),
]
