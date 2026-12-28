from django import forms
from django.conf import settings
from django.contrib.auth.password_validation import validate_password

from .models import User, FoodProviderProfile


class RegistrationForm(forms.Form):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=254)

    role = forms.ChoiceField(
        choices=[
            (User.Role.STUDENT_STAFF, "Student / Staff"),
            (User.Role.PROVIDER, "Food Provider"),
        ]
    )

    password = forms.CharField(
        widget=forms.PasswordInput,
        strip=False,
    )

    confirm_password = forms.CharField(
        widget=forms.PasswordInput,
        strip=False,
    )

    organization_name = forms.CharField(
        max_length=200,
        required=False,
    )

    provider_type = forms.ChoiceField(
        choices=[("", "Select provider type")]
        + list(FoodProviderProfile.ProviderType.choices),
        required=False,
    )

    campus_location = forms.CharField(
        max_length=255,
        required=False,
    )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "Email already registered."
            )

        allowed_domains = settings.INSTITUTIONAL_EMAIL_DOMAINS
        domain = email.rsplit("@", 1)[1]

        if domain not in allowed_domains:
            raise forms.ValidationError(
                "Please use an institutional email address."
            )

        return email

    def clean(self):
        cleaned_data = super().clean()

        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")

        if password and password != confirm_password:
            self.add_error(
                "confirm_password",
                "Passwords do not match.",
            )

        if password:
            candidate = User(
                email=cleaned_data.get("email", ""),
                full_name=cleaned_data.get("full_name", ""),
            )

            try:
                validate_password(password, user=candidate)
            except forms.ValidationError as error:
                self.add_error("password", error)

        if cleaned_data.get("role") == User.Role.PROVIDER:
            required_fields = [
                "organization_name",
                "provider_type",
                "campus_location",
            ]

            for field in required_fields:
                if not cleaned_data.get(field):
                    self.add_error(
                        field,
                        "This field is required for food providers.",
                    )

        return cleaned_data


class LoginForm(forms.Form):
    email = forms.EmailField()

    password = forms.CharField(
        widget=forms.PasswordInput,
        strip=False,
    )

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name"]


class ProviderProfileForm(forms.ModelForm):
    class Meta:
        model = FoodProviderProfile
        fields = [
            "organization_name",
            "provider_type",
            "campus_location",
        ]

class CoordinatorCreationForm(forms.Form):

    full_name = forms.CharField(
        max_length=150,
    )

    email = forms.EmailField(
        max_length=254,
    )

    password = forms.CharField(
        widget=forms.PasswordInput,
        strip=False,
    )

    confirm_password = forms.CharField(
        widget=forms.PasswordInput,
        strip=False,
    )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        domain = email.rsplit("@", 1)[-1]

        if domain not in settings.INSTITUTIONAL_EMAIL_DOMAINS:
            raise forms.ValidationError(
                "Please use an institutional email address."
            )

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email already exists."
            )

        return email

    def clean(self):
        data = super().clean()

        password = data.get("password")
        confirm_password = data.get("confirm_password")

        if password and confirm_password:
            if password != confirm_password:
                self.add_error(
                    "confirm_password",
                    "Passwords do not match.",
                )

        if password:
            candidate = User(
                email=data.get("email", ""),
                full_name=data.get("full_name", ""),
                role=User.Role.COORDINATOR,
            )

            try:
                validate_password(password, candidate)

            except forms.ValidationError as error:
                self.add_error("password", error)

        return data

