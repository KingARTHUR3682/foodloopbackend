from django import forms
from django.utils import timezone

from .models import Feedback


class FeedbackForm(forms.ModelForm):

    rating = forms.TypedChoiceField(
        choices=[
            (5, "5 - Excellent"),
            (4, "4 - Good"),
            (3, "3 - Average"),
            (2, "2 - Poor"),
            (1, "1 - Very Poor"),
        ],
        coerce=int,
    )

    class Meta:
        model = Feedback

        fields = [
            "rating",
            "comment",
        ]

        widgets = {
            "comment": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Share your food experience...",
                }
            ),
        }


class ReportFilterForm(forms.Form):

    period_start = forms.DateField(
        label="Start Date",
        widget=forms.DateInput(
            attrs={"type": "date"}
        ),
    )

    period_end = forms.DateField(
        label="End Date",
        widget=forms.DateInput(
            attrs={"type": "date"}
        ),
    )

    def clean(self):
        data = super().clean()

        start = data.get("period_start")
        end = data.get("period_end")

        if start and end:

            if end < start:
                raise forms.ValidationError(
                    "End date cannot be earlier than start date."
                )

            if end > timezone.localdate():
                raise forms.ValidationError(
                    "End date cannot be in the future."
                )

        return data
