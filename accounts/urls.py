from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path(
        "register/",
        views.register_view,
        name="register",
    ),

    path(
        "login/",
        views.login_view,
        name="login",
    ),

    path(
        "logout/",
        views.logout_view,
        name="logout",
    ),

    path(
        "dashboard/",
        views.dashboard_view,
        name="dashboard",
    ),

    path(
        "student/",
        views.student_dashboard,
        name="student_dashboard",
    ),

    path(
        "provider/",
        views.provider_dashboard,
        name="provider_dashboard",
    ),

    path(
        "coordinator/",
        views.coordinator_dashboard,
        name="coordinator_dashboard",
    ),

    path(
        "administrator/",
        views.admin_dashboard,
        name="admin_dashboard",
    ),

    path(
        "manage-users/",
        views.manage_users_view,
        name="manage_users",
    ),

    path(
        "providers/<int:user_id>/review/",
        views.review_provider_view,
        name="review_provider",
    ),

    path(
        "users/<int:user_id>/status/",
        views.change_status_view,
        name="change_status",
    ),

    path(
        "profile/",
        views.profile_view,
        name="profile",
    ),

    path(
        "directory/",
        views.account_directory_view,
        name="account_directory",
    ),

    path(
        "coordinators/create/",
        views.create_coordinator_view,
        name="create_coordinator",
    ),

]
