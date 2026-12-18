import re
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from openpyxl import load_workbook

from appointments.models import (
    Account,
    AppointmentPeriod,
    DispatchGroup,
    FieldActivityStatus,
    FieldActivityType,
    Person,
    PlannerProfile,
    PlanningArea,
    Premise,
    ServicePoint,
)

User = get_user_model()


def clean(value):
    return str(value).strip() if value is not None else ""


def rows(workbook, name):
    values = workbook[name].values
    headings = next(values)
    return [dict(zip(headings, row)) for row in values if any(v is not None for v in row)]


def working_date(anchor, label):
    match = re.fullmatch(r"Next Working Day(?:\+(\d+))?", clean(label))
    if not match:
        raise ValueError(f"Unexpected date description: {label}")
    remaining = int(match.group(1) or 0) + 1
    while remaining:
        anchor += timedelta(days=1)
        if anchor.weekday() < 5:
            remaining -= 1
    return anchor


class Command(BaseCommand):
    help = "Load the initial fictional DAB dataset. Existing bookings are never overwritten."

    def add_arguments(self, parser):
        parser.add_argument("workbook")
        parser.add_argument("--check", action="store_true", help="Validate the import and roll it back")

    @transaction.atomic
    def handle(self, *args, **options):
        if Person.objects.exists() or PlannerProfile.objects.exists() or AppointmentPeriod.objects.exists():
            raise CommandError("The dataset has already been loaded. Use a fresh database for a new demonstration.")
        try:
            self.load(options["workbook"])
        except (ValueError, KeyError, OSError) as exc:
            raise CommandError(str(exc)) from exc
        if options["check"]:
            transaction.set_rollback(True)
            self.stdout.write("Validation complete; no records saved.")
        else:
            self.stdout.write(self.style.SUCCESS("Dataset imported. No customer or planner passwords have been set."))

    def load(self, path):
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            self.load_rows(wb)
        finally:
            wb.close()

    def load_rows(self, wb):
        customer, _ = Group.objects.get_or_create(name="Customer")
        planner, _ = Group.objects.get_or_create(name="Planner")
        for row in rows(wb, "Planning Area"):
            PlanningArea.objects.create(code=clean(row["AREA_ID (PK)"]), name=clean(row["AREA_NAME"]), region=clean(row["REGION"]))
        for row in rows(wb, "Dispatch Group"):
            DispatchGroup.objects.create(code=clean(row["DISP_GRP (PK)"]), area_id=clean(row["AREA_ID (FK)"]), existing_addresses=int(row["Existing addresses"]))
        people = rows(wb, "Person")
        accounts = rows(wb, "Account")
        premises = rows(wb, "Premise")
        points = rows(wb, "Service Point")
        # The workbook has one account, premise and service point for each person.
        # Check both sides of the supplied links before removing the duplicated keys.
        account_by_id = {clean(r["ACCT_ID (PK)"]): r for r in accounts}
        point_by_id = {clean(r["SP_ID (PK)"]): r for r in points}
        premise_by_id = {clean(r["PREM_ID (PK)"]): r for r in premises}
        if not len(people) == len(accounts) == len(premises) == len(points):
            raise ValueError("The customer tables have different record counts.")
        for row in people:
            per_id = clean(row["PER_ID (PK)"])
            email = clean(row["EMAIL_ID"]).lower()
            if clean(account_by_id[clean(row["ACCT_ID (FK)"])]["PER_ID (FK)"]) != per_id:
                raise ValueError(f"Account link does not match Person {per_id}")
            user = User(username=email, email=email, first_name=clean(row["PER_FORNAME"]), last_name=clean(row["PER_SURNAME"]))
            user.set_unusable_password()
            user.full_clean(exclude=["password"])
            user.save()
            user.groups.add(customer)
            person = Person(per_id=per_id, user=user, mobile=clean(row["MPN"]))
            person.full_clean()
            person.save()
        for row in accounts:
            obj = Account(acct_id=clean(row["ACCT_ID (PK)"]), person_id=clean(row["PER_ID (FK)"]), sa_id=clean(row["SA_ID"]))
            obj.full_clean()
            obj.save()
        for row in premises:
            sp = clean(row["SP_ID (FK)"])
            prem_id = clean(row["PREM_ID (PK)"])
            acct_id = clean(row["ACCT_ID (FK)"])
            if clean(point_by_id[sp]["PREM_ID (FK)"]) != prem_id or clean(account_by_id[acct_id]["SP_ID (FK)"]) != sp:
                raise ValueError(f"Service point link does not match Premise {prem_id}")
            obj = Premise(prem_id=prem_id, account_id=acct_id, dispatch_group_id=clean(row["DISP_GRP (FK)"]), address=clean(row["ADDRESS"]), postcode=clean(row["POSTCODE"]), occupancy_type=clean(row["OCC_TYPE"]), region=clean(row["REGION"]))
            obj.full_clean()
            obj.save()
        for row in points:
            if clean(row["FA_ID (FK)"]):
                raise ValueError("The initial Service Point data must not contain a booked FA.")
            prem_id = clean(row["PREM_ID (FK)"])
            if clean(premise_by_id[prem_id]["SP_ID (FK)"]) != clean(row["SP_ID (PK)"]):
                raise ValueError("Premise and service point links differ.")
            obj = ServicePoint(sp_id=clean(row["SP_ID (PK)"]), premise_id=prem_id, sp_type=clean(row["SP_TYPE_CD"]), cycle=clean(row["CYC_CD"]), route_code=clean(row["RTE_CD"]))
            obj.full_clean()
            obj.save()
        for row in rows(wb, "Planner Profile"):
            user = User(username=clean(row["USERNAME"]), email=clean(row["EMAIL_ID"]), first_name=clean(row["PLN_FORNAME"]), last_name=clean(row["PLN_SURNAME"]), is_active=bool(row["ACTIVE"]))
            user.set_unusable_password()
            user.full_clean(exclude=["password"])
            user.save()
            user.groups.add(planner)
            PlannerProfile.objects.create(pln_id=clean(row["PLN_ID (PK)"]), user=user, area_id=clean(row["AREA_ID (FK)"]), active=bool(row["ACTIVE"]))
        for row in rows(wb, "Field Activity Type"):
            FieldActivityType.objects.create(code=clean(row["FA_TYPE (PK)"]), description=clean(row["FA_Description"]))
        for row in rows(wb, "Field Activity Status"):
            FieldActivityStatus.objects.create(code=clean(row["FA_STATUS (PK)"]), description=clean(row["Status_Description"]))
        if rows(wb, "Field Activity"):
            raise ValueError("The importer expects the initial empty Field Activity sheet.")
        anchor = timezone.localdate()
        for row in rows(wb, "Appointment Periods"):
            start = timezone.make_aware(datetime.combine(working_date(anchor, row["Start Date"]), row["Start Time"]))
            end = timezone.make_aware(datetime.combine(working_date(anchor, row["End Date"]), row["End Time"]))
            obj = AppointmentPeriod(period_id=clean(row["PERIOD_ID (PK)"]), dispatch_group_id=clean(row["DISP_GRP (FK)"]), starts_at=start, ends_at=end, max_appointments=int(row["Max Appointments"]), existing_appointments=int(row["Scheduled Appointments"]))
            obj.full_clean()
            obj.save()
        self.stdout.write(f"Customers: {Person.objects.count()}; planners: {PlannerProfile.objects.count()}; periods: {AppointmentPeriod.objects.count()}")
