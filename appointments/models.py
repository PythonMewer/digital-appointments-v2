from typing import ClassVar

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

ACTIVE_STATUSES = ("Scheduled", "Rescheduled")
TEN_DIGITS = RegexValidator(r"\A[0-9]{10}\Z", "Enter a ten-digit reference.")


class PlanningArea(models.Model):
    code = models.CharField(max_length=12, primary_key=True)
    name = models.CharField(max_length=60)
    region = models.CharField(max_length=20)

    def __str__(self):
        return self.name


class DispatchGroup(models.Model):
    code = models.CharField(max_length=12, primary_key=True)
    area = models.ForeignKey(PlanningArea, on_delete=models.PROTECT)
    existing_addresses = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.code


class Person(models.Model):
    per_id = models.CharField(max_length=10, primary_key=True, validators=[TEN_DIGITS])
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    mobile = models.CharField(max_length=20, blank=True)

    def __str__(self):
        return self.user.get_full_name()


class Account(models.Model):
    acct_id = models.CharField(max_length=10, primary_key=True, validators=[TEN_DIGITS])
    person = models.OneToOneField(Person, on_delete=models.PROTECT)
    sa_id = models.CharField(max_length=10)


class Premise(models.Model):
    prem_id = models.CharField(max_length=10, primary_key=True, validators=[TEN_DIGITS])
    account = models.OneToOneField(Account, on_delete=models.PROTECT)
    dispatch_group = models.ForeignKey(DispatchGroup, on_delete=models.PROTECT)
    address = models.CharField(max_length=200)
    postcode = models.CharField(max_length=10)
    occupancy_type = models.CharField(max_length=20)
    region = models.CharField(max_length=20)


class ServicePoint(models.Model):
    sp_id = models.CharField(max_length=10, primary_key=True, validators=[TEN_DIGITS])
    premise = models.OneToOneField(Premise, on_delete=models.PROTECT)
    sp_type = models.CharField(max_length=20)
    cycle = models.CharField(max_length=12)
    route_code = models.CharField(max_length=12)


class PlannerProfile(models.Model):
    pln_id = models.CharField(max_length=12, primary_key=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    area = models.ForeignKey(PlanningArea, on_delete=models.PROTECT)
    active = models.BooleanField(default=True)


class AppointmentPeriod(models.Model):
    period_id = models.CharField(max_length=20, primary_key=True)
    dispatch_group = models.ForeignKey(DispatchGroup, on_delete=models.PROTECT)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    max_appointments = models.PositiveIntegerField()
    existing_appointments = models.PositiveIntegerField(default=0)
    dab_appointments = models.PositiveIntegerField(default=0)

    class Meta:
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(condition=Q(ends_at__gt=F("starts_at")), name="period_valid_range"),
            models.CheckConstraint(condition=Q(max_appointments__gte=F("existing_appointments") + F("dab_appointments")), name="period_capacity"),
            models.UniqueConstraint(fields=["dispatch_group", "starts_at", "ends_at"], name="unique_period"),
        ]

    @property
    def remaining(self):
        return self.max_appointments - self.existing_appointments - self.dab_appointments

    def __str__(self):
        return f"{timezone.localtime(self.starts_at):%a %d %b %Y %H:%M}â€“{timezone.localtime(self.ends_at):%H:%M} ({self.remaining} available)"


class FieldActivityType(models.Model):
    code = models.CharField(max_length=5, primary_key=True)
    description = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.code} â€“ {self.description}"


class FieldActivityStatus(models.Model):
    code = models.CharField(max_length=12, primary_key=True)
    description = models.CharField(max_length=100)

    def __str__(self):
        return self.code


class FieldActivity(models.Model):
    fa_id = models.CharField(max_length=10, primary_key=True, editable=False, validators=[TEN_DIGITS])
    service_point = models.ForeignKey(ServicePoint, on_delete=models.PROTECT)
    period = models.ForeignKey(AppointmentPeriod, on_delete=models.PROTECT)
    fa_type = models.ForeignKey(FieldActivityType, on_delete=models.PROTECT)
    status = models.ForeignKey(FieldActivityStatus, on_delete=models.PROTECT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_activities")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="updated_activities")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints: ClassVar[list[models.BaseConstraint]] = [
             models.UniqueConstraint(fields=["service_point"], condition=Q(status_id__in=ACTIVE_STATUSES), name="one_active_per_point")]


class AuditEvent(models.Model):
    activity = models.ForeignKey(FieldActivity, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=30)
    old_period = models.ForeignKey(AppointmentPeriod, null=True, on_delete=models.PROTECT, related_name="audit_old")
    new_period = models.ForeignKey(AppointmentPeriod, null=True, on_delete=models.PROTECT, related_name="audit_new")
    timestamp = models.DateTimeField(auto_now_add=True)

