from django.core.management.base import BaseCommand
from django.db.models import Sum

from appointments.models import AppointmentPeriod, FieldActivity, Person, PlannerProfile


class Command(BaseCommand):
    help = "Show aggregate dataset counts for assessment evidence."

    def handle(self, *args, **options):
        totals = AppointmentPeriod.objects.aggregate(maximum=Sum("max_appointments"), existing=Sum("existing_appointments"), dab=Sum("dab_appointments"))
        self.stdout.write(f"Customers: {Person.objects.count()}")
        self.stdout.write(f"Planners: {PlannerProfile.objects.count()}")
        self.stdout.write(f"Periods: {AppointmentPeriod.objects.count()}")
        self.stdout.write(f"Field Activities: {FieldActivity.objects.count()}")
        self.stdout.write(str(totals))
