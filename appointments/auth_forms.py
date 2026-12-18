from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .roles import role


class CustomerLoginForm(AuthenticationForm):
    username = forms.EmailField(label="Email address", max_length=150)

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if role(user) != "Customer":
            raise self.get_invalid_login_error()


class InternalLoginForm(AuthenticationForm):
    username = forms.CharField(label="Username", max_length=150)

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if role(user) not in ("Planner", "Administrator"):
            raise self.get_invalid_login_error()
