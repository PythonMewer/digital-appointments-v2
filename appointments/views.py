from django.shortcuts import get_object_or_404, render

from .auth_views import portal_required
from .availability import available_periods, change_block_reason
from .models import ACTIVE_STATUSES, FieldActivity
from .roles import role, scoped_points


def _dashboard(request, internal):
    points = scoped_points(request.user).order_by("premise__account__person__user__last_name", "pk")
    return render(request, "appointments/dashboard.html", {"points": points, "internal": internal, "administrator": role(request.user) == "Administrator"})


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
    })


@portal_required()
def customer_detail(request, sp_id):
    return _detail(request, sp_id, False)


@portal_required(internal=True)
def internal_detail(request, sp_id):
    return _detail(request, sp_id, True)
