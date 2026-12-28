from django import forms
from django.utils import timezone

from .models import FoodListing


class FoodListingForm(forms.ModelForm):

    class Meta:
        model = FoodListing

        fields = [
            "title",
            "description",
            "dietary_category",
            "pickup_location",
            "total_portions",
            "collection_deadline",
        ]

        widgets = {
            "description": forms.Textarea(
                attrs={"rows": 4}
            ),
            "total_portions": forms.NumberInput(
                attrs={"min": 1}
            ),
            "collection_deadline": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M",
                attrs={"type": "datetime-local"},
            ),
        }

    def clean_total_portions(self):
        total = self.cleaned_data["total_portions"]

        if total <= 0:
            raise forms.ValidationError(
                "Total portions must be greater than zero."
            )

        return total

    def clean_collection_deadline(self):
        deadline = self.cleaned_data["collection_deadline"]

        if deadline <= timezone.now():
            raise forms.ValidationError(
                "Collection deadline must be in the future."
            )

        return deadline


class CatalogFilterForm(forms.Form):

    q = forms.CharField(
        required=False,
        max_length=200,
        label="Search",
    )

    dietary_category = forms.ChoiceField(
        choices=[("", "All categories")]
        + list(FoodListing.DietaryCategory.choices),
        required=False,
    )

    location = forms.CharField(
        required=False,
        max_length=255,
    )

    remaining_time = forms.ChoiceField(
        choices=[
            ("", "Any time"),
            ("30", "Within 30 minutes"),
            ("60", "Within 1 hour"),
            ("120", "Within 2 hours"),
            ("1440", "Within 24 hours"),
        ],
        required=False,
    )
