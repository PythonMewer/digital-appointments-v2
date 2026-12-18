import secrets

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F

from .availability import available_periods
from .models import ACTIVE_STATUSES, AppointmentPeriod, AuditEvent, FieldActivity, ServicePoint
from .roles import allowed_fa_types, role, scoped_points


def generate_fa_id(sp_id):
    if len(sp_id) != 10 or not sp_id.isascii() or not sp_id.isdigit():
        raise ValidationError("Invalid Service Point ID.")
    return f"{sp_id[:3]}{secrets.randbelow(10_000_000):07d}"


def _point(user, sp_id):
    # Lock the service point before making any changes to its booking.
    if not scoped_points(user).filter(pk=sp_id).exists():
        raise PermissionDenied
    return ServicePoint.objects.select_for_update().get(pk=sp_id)


def _periods(*ids):
    # Always lock periods in the same order to reduce the risk of deadlocks.
    return {p.pk: p for p in AppointmentPeriod.objects.select_for_update().filter(pk__in=ids).order_by("pk")}


def _reserve(point, period):
    if period is None or not available_periods(point).filter(pk=period.pk).exists():
        raise ValidationError("That appointment is no longer available. Please select another period.")
    changed = AppointmentPeriod.objects.filter(pk=period.pk, max_appointments__gt=F("existing_appointments") + F("dab_appointments")).update(dab_appointments=F("dab_appointments") + 1)
    if changed != 1:
        raise ValidationError("That appointment period is full.")


def _create(point, period, actor, fa_type):
    # The primary key is the final check against duplicate references.
    for _ in range(100):
        activity, created = FieldActivity.objects.get_or_create(
            fa_id=generate_fa_id(point.pk),
            defaults={"service_point": point, "period": period, "fa_type_id": fa_type,
                      "status_id": "Scheduled", "created_by": actor, "updated_by": actor},
        )
        if created:
            return activity
    raise ValidationError("Unable to generate a unique Field Activity reference.")


def _audit(activity, actor, action, old=None, new=None):
    AuditEvent.objects.create(activity=activity, actor=actor, action=action, old_period=old, new_period=new)


@transaction.atomic
def book(user, sp_id, period_id, fa_type=None):
    point = _point(user, sp_id)
    if role(user) == "Customer" and fa_type is None:
        fa_type = "SMRP"
    if fa_type not in allowed_fa_types(user):
        raise PermissionDenied("You cannot select that Field Activity Type.")
    if FieldActivity.objects.filter(service_point=point, status_id__in=ACTIVE_STATUSES).exists():
        raise ValidationError("An active appointment already exists.")
    period = _periods(period_id).get(period_id)
    _reserve(point, period)
    activity = _create(point, period, user, fa_type)
    _audit(activity, user, "Scheduled", new=period)
    return activity
