from datetime import datetime, time
from threading import Barrier, Thread
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import close_old_connections, connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from . import services
from .availability import booking_days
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

User = get_user_model()
TEST_PASSWORD = "Temporary-test-only!92z"


def make_fixture():
    customer_group = Group.objects.create(name="Customer")
    planner_group = Group.objects.create(name="Planner")
    for code in ("SMRP", "MINV", "LKINV"):
        FieldActivityType.objects.create(code=code, description=code)
    for code in ("Scheduled", "Rescheduled", "Cancelled", "Completed"):
        FieldActivityStatus.objects.create(code=code, description=code)
    essex = PlanningArea.objects.create(code="ESSX", name="Essex", region="ESSX")
    suffolk = PlanningArea.objects.create(code="SFLK", name="Suffolk", region="SFLK")
    etc = DispatchGroup.objects.create(code="ETC", area=essex)
    suf = DispatchGroup.objects.create(code="SUF", area=suffolk)
    points = []
    for n, group in enumerate((etc, etc, suf), start=1):
        user = User.objects.create_user(username=f"customer{n}@example.org", email=f"customer{n}@example.org", password=TEST_PASSWORD)
        user.groups.add(customer_group)
        person = Person.objects.create(per_id=f"{n:010d}", user=user)
        account = Account.objects.create(acct_id=f"{n:010d}", person=person, sa_id=f"{n:010d}")
        premise = Premise.objects.create(prem_id=f"{n:010d}", account=account, dispatch_group=group, address="Example address", postcode="AA1 1AA", occupancy_type="OCCUPIED", region=group.area.region)
        points.append(ServicePoint.objects.create(sp_id=f"123{n:07d}", premise=premise, sp_type="HHWATER", cycle="SH01", route_code="TEST"))
    planner = User.objects.create_user(username="PLANNER", password=TEST_PASSWORD)
    planner.groups.add(planner_group)
    PlannerProfile.objects.create(pln_id="PLN001", user=planner, area=essex)
    admin = User.objects.create_superuser(username="admin", password=TEST_PASSWORD)
    day = booking_days()[0]
    periods = []
    for n, group, hour in ((1, etc, 7), (2, etc, 12), (3, suf, 7)):
        periods.append(AppointmentPeriod.objects.create(period_id=f"{group.pk}{n:05d}", dispatch_group=group,
            starts_at=timezone.make_aware(datetime.combine(day, time(hour))),
            ends_at=timezone.make_aware(datetime.combine(day, time(hour+5))),
            max_appointments=5, existing_appointments=2))
    return points, periods, planner, admin


class BookingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.points, cls.periods, cls.planner, cls.admin = make_fixture()
        cls.point = cls.points[0]
        cls.customer = cls.point.premise.account.person.user
        cls.first, cls.second, cls.other = cls.periods

    def test_booking_reference_and_capacity(self):
        fa = services.book(self.customer, self.point.pk, self.first.pk)
        self.assertRegex(fa.pk, r"^[0-9]{10}$")
        self.assertEqual(fa.pk[:3], self.point.pk[:3])
        self.assertEqual((fa.fa_type_id, fa.status_id), ("SMRP", "Scheduled"))
        self.first.refresh_from_db()
        self.assertEqual((self.first.existing_appointments, self.first.dab_appointments), (2, 1))

    def test_leading_zero(self):
        with patch("appointments.services.secrets.randbelow", return_value=3):
            self.assertEqual(services.generate_fa_id("0012345678"), "0010000003")

    def test_collision_retried(self):
        original = services.book(self.customer, self.point.pk, self.first.pk)
        another = self.points[1]
        with patch("appointments.services.generate_fa_id", side_effect=[original.pk, "1239999999"]):
            created = services.book(self.planner, another.pk, self.first.pk, "MINV")
        self.assertEqual(created.pk, "1239999999")
        self.assertEqual(FieldActivity.objects.count(), 2)

    def test_customer_cannot_choose_investigation(self):
        for code in ("MINV", "LKINV", "INVALID"):
            with self.subTest(code=code), self.assertRaises(PermissionDenied):
                services.book(self.customer, self.point.pk, self.first.pk, code)
        self.assertFalse(FieldActivity.objects.exists())

    def test_planner_can_choose_each_type(self):
        for code in ("SMRP", "MINV", "LKINV"):
            with self.subTest(code=code):
                fa = services.book(self.planner, self.point.pk, self.first.pk, code)
                self.assertEqual(fa.fa_type_id, code)
                services.cancel(self.planner, self.point.pk, fa.pk)

    def test_administrator_can_book_all_areas(self):
        fa = services.book(self.admin, self.points[2].pk, self.other.pk, "LKINV")
        self.assertEqual(fa.fa_type_id, "LKINV")

    def test_customer_reschedules_new_reference(self):
        original = services.book(self.customer, self.point.pk, self.first.pk)
        changed = services.reschedule(self.customer, self.point.pk, original.pk, self.second.pk)
        original.refresh_from_db()
        self.assertNotEqual(original.pk, changed.pk)
        self.assertRegex(changed.pk, r"^[0-9]{10}$")
        self.assertEqual(changed.pk[:3], self.point.pk[:3])
        self.assertEqual(original.status_id, "Cancelled")
        self.assertEqual(changed.status_id, "Rescheduled")
        self.first.refresh_from_db()
        self.second.refresh_from_db()
        self.assertEqual((self.first.dab_appointments, self.second.dab_appointments), (0, 1))
        with self.assertRaises(ValidationError):
            services.book(self.customer, self.point.pk, self.first.pk)

    def test_staff_reschedules_new_reference(self):
        for staff in (self.planner, self.admin):
            original = services.book(self.planner, self.point.pk, self.first.pk, "MINV")
            changed = services.reschedule(staff, self.point.pk, original.pk, self.second.pk)
            original.refresh_from_db()
            self.assertNotEqual(original.pk, changed.pk)
            self.assertEqual((original.status_id, changed.status_id, changed.fa_type_id), ("Cancelled", "Rescheduled", "MINV"))
            services.cancel(staff, self.point.pk, changed.pk)

    def test_full_replacement_does_not_lose_original(self):
        original = services.book(self.customer, self.point.pk, self.first.pk)
        AppointmentPeriod.objects.filter(pk=self.second.pk).update(max_appointments=2)
        with self.assertRaises(ValidationError):
            services.reschedule(self.admin, self.point.pk, original.pk, self.second.pk)
        original.refresh_from_db()
        self.first.refresh_from_db()
        self.assertEqual((original.status_id, original.period_id, self.first.dab_appointments), ("Scheduled", self.first.pk, 1))

    def test_cancel_preserves_external_allocations(self):
        fa = services.book(self.customer, self.point.pk, self.first.pk)
        services.cancel(self.customer, self.point.pk, fa.pk)
        fa.refresh_from_db()
        self.first.refresh_from_db()
        self.assertEqual((fa.status_id, self.first.existing_appointments, self.first.dab_appointments), ("Cancelled", 2, 0))
        self.assertTrue(AuditEvent.objects.filter(activity=fa, action="Cancelled").exists())

    def test_wrong_group_or_full_slot(self):
        with self.assertRaises(ValidationError):
            services.book(self.customer, self.point.pk, self.other.pk)
        AppointmentPeriod.objects.filter(pk=self.first.pk).update(max_appointments=2)
        with self.assertRaises(ValidationError):
            services.book(self.customer, self.point.pk, self.first.pk)

    def test_booking_via_browser(self):
        self.client.force_login(self.customer, backend="django.contrib.auth.backends.ModelBackend")
        response = self.client.post(reverse("customer_book", args=[self.point.pk]), {"period": self.first.pk}, follow=True)
        self.assertContains(response, "Appointment booked successfully.")
        self.assertEqual(FieldActivity.objects.get().fa_type_id, "SMRP")

    def test_customer_dashboard_shows_new_or_view(self):
        self.client.force_login(self.customer, backend="django.contrib.auth.backends.ModelBackend")
        response = self.client.get(reverse("customer_dashboard"))
        self.assertNotContains(response, "Dispatch Group")
        self.assertNotContains(response, "Service Point")
        self.assertContains(response, ">New</a>")
        fa = services.book(self.customer, self.point.pk, self.first.pk)
        self.assertContains(self.client.get(reverse("customer_dashboard")), ">View</a>")
        services.cancel(self.customer, self.point.pk, fa.pk)
        self.assertContains(self.client.get(reverse("customer_dashboard")), ">New</a>")

    def test_customer_period_selector_hides_capacity(self):
        self.client.force_login(self.customer, backend="django.contrib.auth.backends.ModelBackend")
        response = self.client.get(reverse("customer_detail", args=[self.point.pk]))
        self.assertContains(response, '<select name="period"')
        self.assertNotContains(response, "3 available")
        self.assertNotContains(response, "Dispatch Group")
        self.assertNotContains(response, "Postcode")
        self.assertNotContains(response, self.customer.email)
        AppointmentPeriod.objects.filter(pk=self.first.pk).update(max_appointments=2)
        response = self.client.get(reverse("customer_detail", args=[self.point.pk]))
        self.assertNotContains(response, f'value="{self.first.pk}"')

    def test_internal_portal_retains_operational_details(self):
        self.client.force_login(self.planner, backend="django.contrib.auth.backends.ModelBackend")
        self.assertContains(self.client.get(reverse("internal_dashboard")), "Dispatch Group")
        response = self.client.get(reverse("internal_detail", args=[self.point.pk]))
        self.assertContains(response, '<select name="period"')
        self.assertContains(response, "3 available")
        self.assertContains(response, "Postcode")
        self.assertContains(response, self.customer.email)

    def test_customer_can_change_existing_investigation(self):
        for code in ("MINV", "LKINV"):
            with self.subTest(code=code):
                original = services.book(self.planner, self.point.pk, self.first.pk, code)
                replacement = services.reschedule(self.customer, self.point.pk, original.pk, self.second.pk)
                original.refresh_from_db()
                self.assertNotEqual(original.pk, replacement.pk)
                self.assertEqual((original.status_id, replacement.status_id, replacement.fa_type_id), ("Cancelled", "Rescheduled", code))
                services.cancel(self.customer, self.point.pk, replacement.pk)
                replacement.refresh_from_db()
                self.assertEqual(replacement.status_id, "Cancelled")
                direct = services.book(self.planner, self.point.pk, self.first.pk, code)
                services.cancel(self.customer, self.point.pk, direct.pk)
                direct.refresh_from_db()
                self.assertEqual(direct.status_id, "Cancelled")

    def test_customer_changes_blocked_on_visit_day_before_start(self):
        from datetime import timedelta
        original = services.book(self.planner, self.point.pk, self.first.pk, "LKINV")
        visit_day = timezone.localtime(self.first.starts_at).date()
        midnight = timezone.make_aware(datetime.combine(visit_day, time(0)))
        # A customer may change the appointment one second before the cut-off.
        from .availability import change_block_reason
        with patch("django.utils.timezone.now", return_value=midnight - timedelta(seconds=1)):
            self.assertEqual(change_block_reason(original, self.customer), "")
        with patch("django.utils.timezone.now", return_value=midnight):
            with self.assertRaisesMessage(ValidationError, "on or after the day of the visit"):
                services.reschedule(self.customer, self.point.pk, original.pk, self.second.pk)
            with self.assertRaisesMessage(ValidationError, "on or after the day of the visit"):
                services.cancel(self.customer, self.point.pk, original.pk)
            # Staff can still cancel before the appointment starts.
            self.assertEqual(change_block_reason(original, self.planner), "")
        original.refresh_from_db()
        self.first.refresh_from_db()
        self.second.refresh_from_db()
        self.assertEqual(original.status_id, "Scheduled")
        self.assertEqual((self.first.dab_appointments, self.second.dab_appointments), (1, 0))
        self.assertEqual(FieldActivity.objects.count(), 1)

    def test_staff_can_cancel_on_visit_day_before_start(self):
        from datetime import timedelta
        original = services.book(self.planner, self.point.pk, self.first.pk, "SMRP")
        with patch("django.utils.timezone.now", return_value=self.first.starts_at - timedelta(hours=1)):
            services.cancel(self.planner, self.point.pk, original.pk)
        original.refresh_from_db()
        self.assertEqual(original.status_id, "Cancelled")

    def test_customer_visit_day_restriction_cannot_be_bypassed_by_post(self):
        original = services.book(self.planner, self.point.pk, self.first.pk, "MINV")
        visit_day = timezone.localtime(self.first.starts_at).date()
        midnight = timezone.make_aware(datetime.combine(visit_day, time(0)))
        # Make the proposed replacement a valid future slot on a different day.
        from datetime import timedelta
        next_day = visit_day + timedelta(days=1)
        while next_day.weekday() >= 5:
            next_day += timedelta(days=1)
        self.second.starts_at = timezone.make_aware(datetime.combine(next_day, time(12)))
        self.second.ends_at = timezone.make_aware(datetime.combine(next_day, time(17)))
        self.second.save(update_fields=["starts_at", "ends_at"])
        with patch("django.utils.timezone.now", return_value=midnight):
            self.client.force_login(self.customer, backend="django.contrib.auth.backends.ModelBackend")
            detail = self.client.get(reverse("customer_detail", args=[self.point.pk]))
            self.assertContains(detail, "on or after the day of the visit")
            self.assertNotContains(detail, reverse("customer_reschedule", args=[self.point.pk, original.pk]))
            self.assertNotContains(detail, reverse("customer_cancel", args=[self.point.pk, original.pk]))
            response = self.client.post(reverse("customer_reschedule", args=[self.point.pk, original.pk]), {"period": self.second.pk}, follow=True)
            self.assertContains(response, "on or after the day of the visit")
            response = self.client.post(reverse("customer_cancel", args=[self.point.pk, original.pk]), follow=True)
            self.assertContains(response, "on or after the day of the visit")
        original.refresh_from_db()
        self.first.refresh_from_db()
        self.second.refresh_from_db()
        self.assertEqual(original.status_id, "Scheduled")
        self.assertEqual((self.first.dab_appointments, self.second.dab_appointments), (1, 0))
        self.assertEqual(FieldActivity.objects.count(), 1)

    def test_capacity_below_allocations_rejected(self):
        self.client.force_login(self.admin, backend="django.contrib.auth.backends.ModelBackend")
        self.client.post(reverse("change_capacity", args=[self.first.pk]), {"capacity": 1})
        self.first.refresh_from_db()
        self.assertEqual(self.first.max_appointments, 5)



class ConcurrencyTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_two_customers_compete_for_final_slot(self):
        points, periods, _, _ = make_fixture()
        period = periods[0]
        AppointmentPeriod.objects.filter(pk=period.pk).update(max_appointments=3)
        barrier = Barrier(2, timeout=10)
        results = []

        def worker(point):
            close_old_connections()
            try:
                user = User.objects.get(pk=point.premise.account.person.user_id)
                barrier.wait()
                services.book(user, point.pk, period.pk)
                results.append("booked")
            except ValidationError:
                results.append("rejected")
            # Capture unexpected worker failures for assertion in the main test thread.
            except Exception as exc:  # noqa: BLE001
                results.append(type(exc).__name__)
            finally:
                # Close all database connections belonging to this worker thread.
                connections.close_all()

        threads = [Thread(target=worker, args=(point,)) for point in points[:2]]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertCountEqual(results, ["booked", "rejected"])
        period.refresh_from_db()
        self.assertEqual(period.dab_appointments, 1)



class SecurityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.points, cls.periods, cls.planner, cls.admin = make_fixture()
        cls.point = cls.points[0]
        cls.customer = cls.point.premise.account.person.user
        cls.first = cls.periods[0]

    def test_customer_access_to_other_record_rejected(self):
        self.client.force_login(self.customer, backend="django.contrib.auth.backends.ModelBackend")
        other = self.points[1]
        self.assertEqual(self.client.get(reverse("customer_detail", args=[other.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("customer_book", args=[other.pk]), {"period": self.first.pk}).status_code, 404)

    def test_planner_access_to_other_region_rejected(self):
        self.client.force_login(self.planner, backend="django.contrib.auth.backends.ModelBackend")
        self.assertEqual(self.client.get(reverse("internal_detail", args=[self.points[2].pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("internal_detail", args=[self.point.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse("change_capacity", args=[self.first.pk]), {"capacity": 10}).status_code, 403)

    def test_customer_cannot_access_internal_portal(self):
        self.client.force_login(self.customer, backend="django.contrib.auth.backends.ModelBackend")
        self.assertEqual(self.client.get(reverse("internal_dashboard")).status_code, 403)
        self.assertEqual(self.client.post(reverse("change_capacity", args=[self.first.pk]), {"capacity": 10}).status_code, 403)

    def test_posted_fa_type_is_checked_server_side(self):
        self.client.force_login(self.customer, backend="django.contrib.auth.backends.ModelBackend")
        for code in ("MINV", "LKINV"):
            response = self.client.post(reverse("customer_book", args=[self.point.pk]), {"period": self.first.pk, "fa_type": code})
            self.assertEqual(response.status_code, 403)
        self.assertFalse(FieldActivity.objects.exists())

    def test_csrf_rejected(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.customer, backend="django.contrib.auth.backends.ModelBackend")
        self.assertEqual(client.post(reverse("customer_book", args=[self.point.pk]), {"period": self.first.pk}).status_code, 403)
        self.assertFalse(FieldActivity.objects.exists())

    def test_portal_logins(self):
        for user, login_name, dashboard in ((self.customer, "customer_login", "customer_dashboard"), (self.planner, "internal_login", "internal_dashboard"), (self.admin, "internal_login", "internal_dashboard")):
            self.client.logout()
            response = self.client.post(reverse(login_name), {"username": user.username, "password": TEST_PASSWORD})
            self.assertRedirects(response, reverse(dashboard))

    def test_cross_portal_credentials_rejected(self):
        response = self.client.post(reverse("internal_login"), {"username": self.customer.username, "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        # A valid employee username which also looks like an email must still be rejected.
        self.planner.username = "planner@example.org"
        self.planner.save(update_fields=["username"])
        response = self.client.post(reverse("customer_login"), {"username": self.planner.username, "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_anonymous_redirects_to_correct_portal(self):
        self.assertRedirects(self.client.get(reverse("customer_dashboard")), reverse("customer_login"))
        self.assertRedirects(self.client.get(reverse("internal_dashboard")), reverse("internal_login"))

    def test_sql_like_input_rejected_by_authentication(self):
        response = self.client.post(reverse("internal_login"), {"username": "' OR '1'='1", "password": "invalid"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_script_is_displayed_as_text(self):
        from django.utils.html import escape
        text = '<script>alert("demo")</script>'
        premise = self.point.premise
        premise.address = text
        premise.save()
        self.client.force_login(self.customer, backend="django.contrib.auth.backends.ModelBackend")
        response = self.client.get(reverse("customer_detail", args=[self.point.pk]))
        self.assertContains(response, escape(text))
        self.assertNotContains(response, text)

    def test_activation_code_single_use(self):
        from django.contrib.auth.tokens import default_token_generator
        self.customer.set_unusable_password()
        self.customer.save(update_fields=["password"])
        response = self.client.post(reverse("customer_login"), {"username": self.customer.username, "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        code = default_token_generator.make_token(self.customer)
        form = {"email": self.customer.email, "person_id": self.customer.person.pk, "account_id": self.customer.person.account.pk,
                "code": code, "password": "New-fictional-password!57", "confirm": "New-fictional-password!57"}
        self.assertRedirects(self.client.post(reverse("register"), form), reverse("customer_login"))
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.check_password(form["password"]))
        self.assertNotEqual(self.customer.password, form["password"])
        self.assertEqual(self.client.post(reverse("register"), form).status_code, 200)
        self.assertFalse(default_token_generator.check_token(self.customer, code))

    def test_activation_wrong_account_rejected(self):
        from django.contrib.auth.tokens import default_token_generator
        self.customer.set_unusable_password()
        self.customer.save(update_fields=["password"])
        form = {"email": self.customer.email, "person_id": self.customer.person.pk, "account_id": "9999999999",
                "code": default_token_generator.make_token(self.customer), "password": TEST_PASSWORD, "confirm": TEST_PASSWORD}
        self.assertEqual(self.client.post(reverse("register"), form).status_code, 200)
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.has_usable_password())

    def test_activation_expired_code_rejected(self):
        from datetime import timedelta

        from django.contrib.auth.tokens import default_token_generator
        self.customer.set_unusable_password()
        self.customer.save(update_fields=["password"])
        with patch.object(default_token_generator, "_now", return_value=default_token_generator._now() - timedelta(hours=2)):
            code = default_token_generator.make_token(self.customer)
        self.assertFalse(default_token_generator.check_token(self.customer, code))

    def test_inactive_planner_denied(self):
        PlannerProfile.objects.filter(user=self.planner).update(active=False)
        self.assertEqual(self.client.post(reverse("internal_login"), {"username": self.planner.username, "password": TEST_PASSWORD}).status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_is_post_only(self):
        self.client.force_login(self.customer, backend="django.contrib.auth.backends.ModelBackend")
        self.assertEqual(self.client.get(reverse("customer_logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("customer_logout")), reverse("customer_login"))
        self.assertRedirects(self.client.get(reverse("customer_dashboard")), reverse("customer_login"))

    def test_repeated_login_failures_throttled(self):
        for _ in range(5):
            self.client.post(reverse("customer_login"), {"username": self.customer.username, "password": "incorrect"})
        response = self.client.post(reverse("customer_login"), {"username": self.customer.username, "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 429)
        self.assertNotIn("_auth_user_id", self.client.session)


class DashboardPaginationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.points, cls.periods, cls.planner, cls.admin = make_fixture()
        # A Suffolk customer with an earlier surname must still follow Essex.
        for point, surname in zip(cls.points, ("Zulu", "Baker", "Adams")):
            user = point.premise.account.person.user
            user.last_name = surname
            user.save(update_fields=["last_name"])

    def test_admin_dashboard_orders_by_dispatch_group_and_paginates(self):
        self.client.force_login(self.admin, backend="django.contrib.auth.backends.ModelBackend")
        with patch("appointments.views.DASHBOARD_PAGE_SIZE", 2):
            url = reverse("internal_dashboard")
            first = self.client.get(url)
            second = self.client.get(url, {"page": 2})
            self.assertEqual(first.context["page_obj"].paginator.count, 3)
            self.assertEqual(first.context["page_obj"].paginator.num_pages, 2)
            self.assertEqual([p.pk for p in first.context["points"]],
                             [self.points[1].pk, self.points[0].pk])
            self.assertEqual([p.pk for p in second.context["points"]], [self.points[2].pk])
            self.assertContains(first, "Page 1 of 2")
            self.assertContains(second, "Page 2 of 2")
            self.assertEqual(self.client.get(url, {"page": "invalid"}).context["page_obj"].number, 1)

    def test_planner_pagination_only_includes_assigned_area(self):
        self.client.force_login(self.planner, backend="django.contrib.auth.backends.ModelBackend")
        with patch("appointments.views.DASHBOARD_PAGE_SIZE", 1):
            url = reverse("internal_dashboard")
            first = self.client.get(url)
            second = self.client.get(url, {"page": 2})
            self.assertEqual(first.context["page_obj"].paginator.count, 2)
            self.assertEqual([p.pk for p in first.context["points"]], [self.points[1].pk])
            self.assertEqual([p.pk for p in second.context["points"]], [self.points[0].pk])

    def test_customer_dashboard_does_not_show_internal_columns_or_pagination(self):
        self.client.force_login(self.points[0].premise.account.person.user,
                                backend="django.contrib.auth.backends.ModelBackend")
        response = self.client.get(reverse("customer_dashboard"), {"page": 2})
        self.assertEqual([p.pk for p in response.context["points"]], [self.points[0].pk])
        self.assertIsNone(response.context["page_obj"])
        self.assertNotContains(response, "Dispatch Group")
        self.assertNotContains(response, "Service Point")
        self.assertNotContains(response, "Customer records pagination")
        self.assertContains(response, ">New</a>")

    def test_active_appointments_first_across_pages(self):
        point = self.points[2]
        services.book(self.admin, point.pk, self.periods[2].pk, "MINV")
        self.client.force_login(self.admin, backend="django.contrib.auth.backends.ModelBackend")
        with patch("appointments.views.DASHBOARD_PAGE_SIZE", 1):
            response = self.client.get(reverse("internal_dashboard"))
            self.assertEqual([p.pk for p in response.context["points"]], [point.pk])
            self.assertContains(response, "Scheduled</span>")
            self.assertContains(response, "MINV</td>")
            self.assertContains(response, ">View</a>")
            self.assertEqual(response.context["active_count"], 1)
            next_page = self.client.get(reverse("internal_dashboard"), {"page": 2})
            self.assertEqual([p.pk for p in next_page.context["points"]], [self.points[1].pk])
            self.assertContains(next_page, ">New</a>")

    def test_internal_filters_and_totals_remain_scoped(self):
        services.book(self.admin, self.points[2].pk, self.periods[2].pk, "MINV")
        services.book(self.planner, self.points[0].pk, self.periods[0].pk, "SMRP")
        self.client.force_login(self.planner, backend="django.contrib.auth.backends.ModelBackend")
        url = reverse("internal_dashboard")
        response = self.client.get(url, {"status": "active", "group": "SUF"})
        self.assertEqual(response.context["total_customers"], 2)
        self.assertEqual(response.context["active_count"], 1)
        self.assertEqual(response.context["dispatch_groups"], ["ETC"])
        self.assertEqual([p.pk for p in response.context["points"]], [self.points[0].pk])
        response = self.client.get(url, {"fa_type": "MINV"})
        self.assertEqual(list(response.context["points"]), [])
        response = self.client.get(url, {"status": "none"})
        self.assertEqual([p.pk for p in response.context["points"]], [self.points[1].pk])

