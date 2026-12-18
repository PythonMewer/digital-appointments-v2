from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from .models import AppointmentPeriod
from .roles import role


def booking_days():
    day = timezone.localdate()
    days = []
    while len(days) < 5:
        day += timedelta(days=1)
        if day.weekday() < 5:
            days.append(day)
    return days


def available_periods(point):
    return AppointmentPeriod.objects.filter(
        dispatch_group=point.premise.dispatch_group,
        starts_at__date__in=booking_days(),
        starts_at__gt=timezone.now(),
        max_appointments__gt=F("existing_appointments") + F("dab_appointments"),
    ).order_by("starts_at", "ends_at")


def change_block_reason(activity, user):
    # Customer self-service closes at midnight on the day of the visit, UK time.
    now = timezone.now()
    starts_at = activity.period.starts_at
    if role(user) == "Customer" and timezone.localtime(starts_at).date() <= timezone.localdate(now):
        return "You cannot reschedule or cancel an appointment on or after the day of the visit."
    if starts_at <= now:
        return "This appointment can no longer be changed."
    return ""
