from django import forms
from django.utils import timezone

from .availability import available_periods
from .models import FieldActivityType
from .roles import allowed_fa_types, role


class AppointmentPeriodChoiceField(forms.ModelChoiceField):
    show_capacity = False

    def label_from_instance(self, period):
        # Capacity figures are useful for planners, but not for customers.
        if self.show_capacity:
            return str(period)
        start = timezone.localtime(period.starts_at)
        end = timezone.localtime(period.ends_at)
        return f"{start:%a %d %b %Y %H:%M}–{end:%H:%M}"


class BookingForm(forms.Form):
    period = AppointmentPeriodChoiceField(queryset=None, label="Appointment period", empty_label="Select an appointment period")
    fa_type = forms.ModelChoiceField(queryset=None, label="Field Activity Type", required=False)

    def __init__(self, *args, point, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["period"].queryset = available_periods(point)
        self.fields["period"].show_capacity = role(user) in ("Planner", "Administrator")
        allowed = allowed_fa_types(user)
        self.fields["fa_type"].queryset = FieldActivityType.objects.filter(pk__in=allowed)
        if allowed == ("SMRP",):
            self.fields["fa_type"].widget = forms.HiddenInput()
            self.fields["fa_type"].initial = "SMRP"
        else:
            self.fields["fa_type"].required = True


class PeriodForm(forms.Form):
    period = AppointmentPeriodChoiceField(queryset=None, label="New appointment period", empty_label="Select an appointment period")

    def __init__(self, *args, point, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["period"].queryset = available_periods(point)
        self.fields["period"].show_capacity = role(user) in ("Planner", "Administrator")
