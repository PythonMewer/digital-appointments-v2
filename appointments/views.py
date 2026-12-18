from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef, Subquery
from urllib.parse import urlencode
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.views.decorators.http import require_POST
from . import services
from .forms import BookingForm, PeriodForm

from .auth_views import portal_required
from .availability import available_periods, change_block_reason
from .models import ACTIVE_STATUSES, FieldActivity
from .roles import role, scoped_points


DASHBOARD_PAGE_SIZE = 25


def _dashboard(request, internal):
    # Scope all records before calculating counts, displaying details or filtering.
    active = FieldActivity.objects.filter(
        service_point_id=OuterRef("pk"), status_id__in=ACTIVE_STATUSES
    ).order_by("-created_at", "-pk")
    points = scoped_points(request.user).annotate(has_active_appointment=Exists(active))
    context = {"internal": internal, "administrator": role(request.user) == "Administrator",
               "page_obj": None}
    if internal:
        latest = FieldActivity.objects.filter(service_point_id=OuterRef("pk")).order_by("-created_at", "-pk")
        points = points.annotate(
            active_status=Subquery(active.values("status_id")[:1]),
            active_type=Subquery(active.values("fa_type_id")[:1]),
            active_start=Subquery(active.values("period__starts_at")[:1]),
            active_end=Subquery(active.values("period__ends_at")[:1]),
            latest_status=Subquery(latest.values("status_id")[:1]),
        )
        # Summary totals and available dispatch groups reflect the user's whole authorised area.
        total = points.count()
        active_count = points.filter(has_active_appointment=True).count()
        groups = list(points.order_by("premise__dispatch_group_id").values_list(
            "premise__dispatch_group_id", flat=True).distinct())
        status = request.GET.get("status", "")
        group = request.GET.get("group", "")
        fa_type = request.GET.get("fa_type", "")
        if status not in ("active", "none", "Scheduled", "Rescheduled"):
            status = ""
        if group not in groups:
            group = ""
        if fa_type not in ("SMRP", "MINV", "LKINV"):
            fa_type = ""
        if status == "active":
            points = points.filter(has_active_appointment=True)
        elif status == "none":
            points = points.filter(has_active_appointment=False)
        elif status:
            points = points.filter(active_status=status)
        if group:
            points = points.filter(premise__dispatch_group_id=group)
        if fa_type:
            points = points.filter(active_type=fa_type)
        # Active appointments appear first across the entire result, not just the current page.
        points = points.order_by(
            "-has_active_appointment", "premise__dispatch_group_id",
            "premise__account__person__user__last_name",
            "premise__account__person__user__first_name", "pk",
        )
        page = Paginator(points, DASHBOARD_PAGE_SIZE).get_page(request.GET.get("page"))
        context.update({"page_obj": page, "total_customers": total,
                        "active_count": active_count, "unbooked_count": total - active_count,
                        "dispatch_groups": groups, "selected_status": status,
                        "selected_group": group, "selected_type": fa_type,
                        "filter_query": urlencode({key: value for key, value in
                            (("status", status), ("group", group), ("fa_type", fa_type)) if value})})
        points = page.object_list
    else:
        points = points.order_by("premise__account__person__user__last_name", "pk")
    context["points"] = points
    return render(request, "appointments/dashboard.html", context)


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
        "period_form": PeriodForm(point=point, user=request.user),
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


def _reschedule(request, sp_id, fa_id, internal):
    point = get_object_or_404(scoped_points(request.user), pk=sp_id)
    form = PeriodForm(request.POST, point=point, user=request.user)
    if form.is_valid():
        try:
            services.reschedule(request.user, point.pk, fa_id, form.cleaned_data["period"].pk)
            messages.success(request, "Appointment rescheduled successfully.")
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
    else:
        messages.error(request, "Please select a valid appointment period.")
    return redirect("internal_detail" if internal else "customer_detail", sp_id=sp_id)


@portal_required()
@require_POST
def customer_reschedule(request, sp_id, fa_id):
    return _reschedule(request, sp_id, fa_id, False)
