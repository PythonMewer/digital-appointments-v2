import secrets

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F

from .availability import available_periods, change_block_reason
from .models import (
    ACTIVE_STATUSES,
    AppointmentPeriod,
    AuditEvent,
    FieldActivity,
    ServicePoint,
)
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


def _create(point, period, actor, fa_type, status="Scheduled"):
    # The primary key is the final check against duplicate references.
    for _ in range(100):
        activity, created = FieldActivity.objects.get_or_create(
            fa_id=generate_fa_id(point.pk),
            defaults={"service_point": point, "period": period, "fa_type_id": fa_type,
                      "status_id": status, "created_by": actor, "updated_by": actor},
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


def _release(period):
    # Existing allocations came from outside DAB and must not be reduced here.
    changed = AppointmentPeriod.objects.filter(pk=period.pk, dab_appointments__gt=0).update(dab_appointments=F("dab_appointments") - 1)
    if changed != 1:
        raise ValidationError("The appointment capacity is inconsistent.")


def _active(point, fa_id, user):
    activity = FieldActivity.objects.filter(pk=fa_id, service_point=point, status_id__in=ACTIVE_STATUSES).first()
    if not activity:
        raise ValidationError("This appointment can no longer be changed.")
    blocked = change_block_reason(activity, user)
    if blocked:
        raise ValidationError(blocked)
    return activity


def _move(point, activity, period_id):
    if activity.period_id == period_id:
        raise ValidationError("Please select a different appointment period.")
    periods = _periods(activity.period_id, period_id)
    old, new = periods[activity.period_id], periods.get(period_id)
    # Reserve the new period before releasing the existing one. Any failure rolls back both.
    _reserve(point, new)
    _release(old)
    return old, new


@transaction.atomic
def reschedule(user, sp_id, fa_id, period_id):
    point = _point(user, sp_id)
    activity = _active(point, fa_id, user)
    old, new = _move(point, activity, period_id)
    # Retain the cancelled FA and allocate a new reference for the replacement.
    activity.status_id = "Cancelled"
    activity.updated_by = user
    activity.save()
    _audit(activity, user, "Replaced", old=old)
    replacement = _create(point, new, user, activity.fa_type_id, status="Rescheduled")
    _audit(replacement, user, "Replacement", old, new)
    return replacement


@transaction.atomic
def cancel(user, sp_id, fa_id):
    point = _point(user, sp_id)
    activity = _active(point, fa_id, user)
    period = _periods(activity.period_id)[activity.period_id]
    _release(period)
    activity.status_id = "Cancelled"
    activity.updated_by = user
    activity.save()
    _audit(activity, user, "Cancelled", old=period)
