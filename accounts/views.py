from django.core.paginator import Paginator
from django.db.models import Q
from .forms import CoordinatorCreationForm
from .services import create_coordinator
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .decorators import role_required
from .forms import (
    RegistrationForm,
    LoginForm,
    ProfileForm,
    ProviderProfileForm,
)
from .models import User, FoodProviderProfile
from .services import (
    register_user,
    review_provider,
    change_account_status,
)


def register_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    form = RegistrationForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            user = register_user(form.cleaned_data)

        except IntegrityError:
            form.add_error(
                "email",
                "Unable to register. This email may already exist.",
            )

        else:
            if user.role == User.Role.PROVIDER:
                messages.success(
                    request,
                    "Registration successful. "
                    "Please wait for administrator approval.",
                )
            else:
                messages.success(
                    request,
                    "Registration successful. You may now log in.",
                )

            return redirect("accounts:login")

    return render(
        request,
        "accounts/register.html",
        {"form": form},
    )


def login_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    form = LoginForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        password = form.cleaned_data["password"]

        candidate = User.objects.filter(email=email).first()

        if (
            candidate
            and candidate.account_status != User.AccountStatus.ACTIVE
            and candidate.check_password(password)
        ):
            status_messages = {
                User.AccountStatus.PENDING:
                    "Account awaiting administrator approval.",

                User.AccountStatus.REJECTED:
                    "Your application was rejected.",

                User.AccountStatus.SUSPENDED:
                    "Account suspended. Contact administrator.",
            }

            form.add_error(
                None,
                status_messages.get(
                    candidate.account_status,
                    "Your account is not active.",
                ),
            )

        else:
            user = authenticate(
                request,
                username=email,
                password=password,
            )

            if user is not None:
                login(request, user)
                return redirect("accounts:dashboard")

            form.add_error(
                None,
                "Invalid email or password.",
            )

    return render(
        request,
        "accounts/login.html",
        {"form": form},
    )


@login_required
@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "You have logged out.")
    return redirect("accounts:login")


@login_required
def dashboard_view(request):
    role_urls = {
        User.Role.STUDENT_STAFF:
            "accounts:student_dashboard",

        User.Role.PROVIDER:
            "accounts:provider_dashboard",

        User.Role.COORDINATOR:
            "accounts:coordinator_dashboard",

        User.Role.ADMIN:
            "accounts:admin_dashboard",
    }

    return redirect(role_urls[request.user.role])


@role_required(User.Role.STUDENT_STAFF)
def student_dashboard(request):
    return render(
        request,
        "accounts/dashboard.html",
        {"dashboard_title": "Student / Staff Dashboard"},
    )


@role_required(User.Role.PROVIDER)
def provider_dashboard(request):
    return render(
        request,
        "accounts/dashboard.html",
        {"dashboard_title": "Food Provider Dashboard"},
    )


@role_required(User.Role.COORDINATOR)
def coordinator_dashboard(request):
    return render(
        request,
        "accounts/dashboard.html",
        {"dashboard_title": "Coordinator Dashboard"},
    )


@role_required(User.Role.ADMIN)
def admin_dashboard(request):
    return render(
        request,
        "accounts/dashboard.html",
        {"dashboard_title": "Administrator Dashboard"},
    )


@role_required(User.Role.ADMIN)
def manage_users_view(request):
    users = User.objects.order_by("-created_at")

    pending_providers = (
        FoodProviderProfile.objects
        .select_related("user")
        .filter(
            user__account_status=User.AccountStatus.PENDING
        )
    )

    return render(
        request,
        "accounts/manage_users.html",
        {
            "users": users,
            "pending_providers": pending_providers,
        },
    )


@role_required(User.Role.ADMIN)
@require_POST
def review_provider_view(request, user_id):
    get_object_or_404(
        User,
        pk=user_id,
        role=User.Role.PROVIDER,
    )

    action = request.POST.get("action")

    if action not in ["approve", "reject"]:
        messages.error(request, "Invalid action.")
        return redirect("accounts:manage_users")

    try:
        review_provider(
            admin=request.user,
            user_id=user_id,
            approve=(action == "approve"),
        )

        messages.success(
            request,
            "Provider application updated.",
        )

    except (ValidationError, FoodProviderProfile.DoesNotExist) as error:
        messages.error(request, str(error))

    return redirect("accounts:manage_users")


@role_required(User.Role.ADMIN)
@require_POST
def change_status_view(request, user_id):
    get_object_or_404(User, pk=user_id)

    new_status = request.POST.get("status")

    try:
        change_account_status(
            admin=request.user,
            user_id=user_id,
            new_status=new_status,
        )

        messages.success(
            request,
            "Account status updated successfully.",
        )

    except ValidationError as error:
        messages.error(request, error.messages[0])

    return redirect("accounts:manage_users")


@role_required(*User.Role.values)
def profile_view(request):
    user = request.user

    provider_profile = (
        FoodProviderProfile.objects
        .filter(user=user)
        .first()
    )

    form = ProfileForm(
        request.POST or None,
        instance=user,
    )

    provider_form = None

    if provider_profile:
        provider_form = ProviderProfileForm(
            request.POST or None,
            instance=provider_profile,
        )

    if request.method == "POST":
        user_valid = form.is_valid()
        provider_valid = (
            provider_form.is_valid()
            if provider_form
            else True
        )

        if user_valid and provider_valid:
            with transaction.atomic():
                # Update only editable fields, not account status.
                User.objects.filter(pk=user.pk).update(
                    full_name=form.cleaned_data["full_name"]
                )

                if provider_form:
                    FoodProviderProfile.objects.filter(
                        pk=provider_profile.pk
                    ).update(**provider_form.cleaned_data)

            messages.success(
                request,
                "Profile updated successfully.",
            )

            return redirect("accounts:profile")

    return render(
        request,
        "accounts/profile.html",
        {
            "form": form,
            "provider_form": provider_form,
        },
    )


@role_required(User.Role.ADMIN)
def create_coordinator_view(request):
    form = CoordinatorCreationForm(
        request.POST or None
    )

    if request.method == "POST" and form.is_valid():
        try:
            coordinator = create_coordinator(
                request.user,
                form.cleaned_data,
            )

        except ValidationError as error:
            form.add_error(None, error)

        except IntegrityError:
            if User.objects.filter(
                email__iexact=form.cleaned_data["email"]
            ).exists():
                form.add_error(
                    "email",
                    "An account with this email already exists.",
                )
            else:
                raise

        else:
            messages.success(
                request,
                f"Coordinator account created: "
                f"{coordinator.email}",
            )

            return redirect(
                "accounts:account_directory"
            )

    return render(
        request,
        "accounts/create_coordinator.html",
        {"form": form},
    )


@role_required(User.Role.ADMIN)
def account_directory_view(request):
    users = User.objects.all().order_by("email")

    keyword = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    status = request.GET.get("status", "")

    if keyword:
        users = users.filter(
            Q(full_name__icontains=keyword)
            | Q(email__icontains=keyword)
        )

    if role in User.Role.values:
        users = users.filter(role=role)

    if status in User.AccountStatus.values:
        users = users.filter(account_status=status)

    paginator = Paginator(users, 20)

    page = paginator.get_page(
        request.GET.get("page")
    )

    return render(
        request,
        "accounts/account_directory.html",
        {
            "page_obj": page,
            "keyword": keyword,
            "selected_role": role,
            "selected_status": status,
            "roles": User.Role.choices,
            "statuses": User.AccountStatus.choices,
        },
    )
