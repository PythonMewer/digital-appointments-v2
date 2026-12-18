from functools import wraps

from django.contrib.auth import login, logout
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from .auth_forms import CustomerLoginForm, InternalLoginForm
from .roles import role


def portal_required(internal=False):
    def decorate(view):
        @wraps(view)
        def checked(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect("internal_login" if internal else "customer_login")
            allowed = ("Planner", "Administrator") if internal else ("Customer",)
            if role(request.user) not in allowed:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return checked
    return decorate


def _login(request, internal):
    if request.user.is_authenticated:
        allowed = ("Planner", "Administrator") if internal else ("Customer",)
        if role(request.user) not in allowed:
            raise PermissionDenied
        return redirect("internal_dashboard" if internal else "customer_dashboard")
    form_class = InternalLoginForm if internal else CustomerLoginForm
    form = form_class(request=request, data=request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect("internal_dashboard" if internal else "customer_dashboard")
    return render(request, "appointments/login.html", {"form": form, "internal": internal})


@require_http_methods(["GET", "POST"])
def customer_login(request):
    return _login(request, False)


@require_http_methods(["GET", "POST"])
def internal_login(request):
    return _login(request, True)


@require_POST
def customer_logout(request):
    logout(request)
    return redirect("customer_login")


@require_POST
def internal_logout(request):
    logout(request)
    return redirect("internal_login")


@portal_required()
def customer_dashboard(request):
    return render(request, "appointments/placeholder.html", {"internal": False})


@portal_required(internal=True)
def internal_dashboard(request):
    return render(request, "appointments/placeholder.html", {"internal": True})
