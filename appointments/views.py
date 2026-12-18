from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.views.decorators.http import require_POST
from . import services
from .forms import BookingForm

from .auth_views import portal_required
from .availability import available_periods, change_block_reason
from .models import ACTIVE_STATUSES, FieldActivity
from .roles import role, scoped_points


DASHBOARD_PAGE_SIZE = 25


def _dashboard(request, internal):
    # Only active appointments prevent a new booking.
    active = FieldActivity.objects.filter(
        service_point_id=OuterRef("pk"), status_id__in=ACTIVE_STATUSES
    )
    points = scoped_points(request.user).annotate(has_active_appointment=Exists(active))
    page = None
    if internal:
        # Group customers by dispatch group, then surname and first name.
        # The service point reference keeps the order consistent between pages.
        points = points.order_by(
            "premise__dispatch_group_id",
            "premise__account__person__user__last_name",
            "premise__account__person__user__first_name",
            "pk",
        )
        page = Paginator(points, DASHBOARD_PAGE_SIZE).get_page(request.GET.get("page"))
        points = page.object_list
    else:
        points = points.order_by("premise__account__person__user__last_name", "pk")
    return render(request, "appointments/dashboard.html", {
        "points": points,
        "page_obj": page,
        "internal": internal,
        "administrator": role(request.user) == "Administrator",
    })


@portal_required()
def customer_dashboard(request):
    return _dashboard(request, False)


@portal_required(internal=True)
def internal_dashboard(request):
    return _dashboard(request, True)


def _detail(request, sp_id, internal):
    point = get_object_or_404(scoped_points(request.user), pk=sp_id)
    activities = FieldActivity.objects.filter(service_point=point).select_related("period", "fa_type", "status").order_by("-created_at")
    active = activities.filter(status_id__in=ACTIVE_STATUSES).first()
    blocked = change_block_reason(active, request.user) if active else ""
    return render(request, "appointments/detail.html", {
        "point": point, "internal": internal, "activities": activities,
        "active": active, "periods": available_periods(point),
        "can_change": bool(active and not blocked), "change_message": blocked,
        "customer": point.premise.account.person.user,
        "booking_form": BookingForm(point=point, user=request.user),
    })


@portal_required()
def customer_detail(request, sp_id):
    return _detail(request, sp_id, False)


@portal_required(internal=True)
def internal_detail(request, sp_id):
    return _detail(request, sp_id, True)


def _book(request, sp_id, internal):
    point = get_object_or_404(scoped_points(request.user), pk=sp_id)
    # Check the submitted type before the form can hide or change it.
    if not internal and request.POST.get("fa_type", "SMRP") not in ("", "SMRP"):
        raise PermissionDenied
    form = BookingForm(request.POST, point=point, user=request.user)
    if form.is_valid():
        try:
            selected = form.cleaned_data["fa_type"]
            services.book(request.user, point.pk, form.cleaned_data["period"].pk, selected.pk if selected else None)
            messages.success(request, "Appointment booked successfully.")
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    else:
        messages.error(request, "Please select a valid appointment period and Field Activity Type.")
    return redirect("internal_detail" if internal else "customer_detail", sp_id=sp_id)


@portal_required()
@require_POST
def customer_book(request, sp_id):
    return _book(request, sp_id, False)


@portal_required(internal=True)
@require_POST
def internal_book(request, sp_id):
    return _book(request, sp_id, True)
