from django.contrib import admin

from .models import (
    Account,
    AppointmentPeriod,
    AuditEvent,
    DispatchGroup,
    FieldActivity,
    FieldActivityStatus,
    FieldActivityType,
    Person,
    PlannerProfile,
    PlanningArea,
    Premise,
    ServicePoint,
)


class InspectionAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


for model in (Account, AppointmentPeriod, AuditEvent, DispatchGroup, FieldActivity, FieldActivityStatus, FieldActivityType, Person, PlannerProfile, PlanningArea, Premise, ServicePoint):
    admin.site.register(model, InspectionAdmin)
