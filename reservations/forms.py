from django import forms


class ReservationForm(forms.Form):
    quantity = forms.IntegerField(
        min_value=1,
        label="Portions",
        widget=forms.NumberInput(
            attrs={"min": 1}
        ),
    )


class VerificationForm(forms.Form):
    code = forms.CharField(
        max_length=100,
        label="QR Token or Manual Code",
        widget=forms.TextInput(
            attrs={
                "placeholder": "FL-XXXX-XXXX",
                "autocomplete": "off",
            }
        ),
    )

    def clean_code(self):
        return self.cleaned_data["code"].strip()
