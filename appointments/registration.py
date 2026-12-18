from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import redirect, render
from django.contrib import messages
from django.views.decorators.http import require_http_methods

from .roles import role


class RegistrationForm(forms.Form):
    email = forms.EmailField(label="Email address")
    person_id = forms.CharField(label="Person ID", max_length=10)
    account_id = forms.CharField(label="Account reference", max_length=10)
    code = forms.CharField(label="Activation or recovery code", max_length=100)
    password = forms.CharField(label="New password", widget=forms.PasswordInput, max_length=128)
    confirm = forms.CharField(label="Confirm password", widget=forms.PasswordInput, max_length=128)

    def clean(self):
        data = super().clean()
        if data.get("password") != data.get("confirm"):
            self.add_error("confirm", "The passwords do not match.")
        return data

    @transaction.atomic
    def save(self):
        data = self.cleaned_data
        user = get_user_model().objects.select_for_update().filter(username=data["email"].strip().lower()).first()
        if (not user or role(user) != "Customer" or user.person.pk != data["person_id"]
                or not hasattr(user.person, "account") or user.person.account.pk != data["account_id"]
                or not default_token_generator.check_token(user, data["code"])):
            raise ValidationError("The details or code could not be verified.")
        validate_password(data["password"], user=user)
        user.set_password(data["password"])
        user.save(update_fields=["password"])


@require_http_methods(["GET", "POST"])
def register(request):
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            form.save()
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Your password has been set. You can now log in.")
            return redirect("customer_login")
    return render(request, "appointments/register.html", {"form": form})
