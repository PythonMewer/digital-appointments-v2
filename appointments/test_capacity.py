from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from .tests import make_fixture


class CapacityPaginationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.points, cls.periods, cls.planner, cls.admin = make_fixture()

    def test_administrator_sees_all_periods_across_pages(self):
        self.client.force_login(self.admin, backend="django.contrib.auth.backends.ModelBackend")
        with patch("appointments.views.CAPACITY_PAGE_SIZE", 1):
            first = self.client.get(reverse("capacity"))
            last = self.client.get(reverse("capacity"), {"page": 3})
            self.assertEqual(first.context["page_obj"].paginator.count, 3)
            self.assertEqual([period.pk for period in first.context["periods"]], [self.periods[0].pk])
            self.assertEqual([period.pk for period in last.context["periods"]], [self.periods[2].pk])
            self.assertContains(first, "Page 1 of 3")
            self.assertContains(last, "Page 3 of 3")
            self.assertContains(first, 'class="capacity-form"')

    def test_planner_only_sees_periods_for_assigned_area(self):
        self.client.force_login(self.planner, backend="django.contrib.auth.backends.ModelBackend")
        with patch("appointments.views.CAPACITY_PAGE_SIZE", 1):
            first = self.client.get(reverse("capacity"))
            second = self.client.get(reverse("capacity"), {"page": 2})
            self.assertEqual(first.context["page_obj"].paginator.count, 2)
            self.assertEqual([period.pk for period in first.context["periods"]], [self.periods[0].pk])
            self.assertEqual([period.pk for period in second.context["periods"]], [self.periods[1].pk])
            self.assertNotContains(first, "Amend capacity")
            self.assertNotContains(second, 'class="capacity-form"')

    def test_capacity_amendment_retains_page(self):
        self.client.force_login(self.admin, backend="django.contrib.auth.backends.ModelBackend")
        period = self.periods[1]
        with patch("appointments.views.CAPACITY_PAGE_SIZE", 1):
            response = self.client.post(reverse("change_capacity", args=[period.pk]),
                                        {"capacity": 8, "page": 2}, follow=True)
            self.assertEqual(response.context["page_obj"].number, 2)
            period.refresh_from_db()
            self.assertEqual(period.max_appointments, 8)
            self.assertContains(response, "Appointment capacity updated.")

    def test_invalid_capacity_retains_page(self):
        self.client.force_login(self.admin, backend="django.contrib.auth.backends.ModelBackend")
        period = self.periods[1]
        with patch("appointments.views.CAPACITY_PAGE_SIZE", 1):
            response = self.client.post(reverse("change_capacity", args=[period.pk]),
                                        {"capacity": 1, "page": 2}, follow=True)
            self.assertEqual(response.context["page_obj"].number, 2)
            period.refresh_from_db()
            self.assertEqual(period.max_appointments, 5)

    def test_planner_cannot_amend_capacity(self):
        self.client.force_login(self.planner, backend="django.contrib.auth.backends.ModelBackend")
        response = self.client.post(reverse("change_capacity", args=[self.periods[0].pk]),
                                    {"capacity": 8, "page": 1})
        self.assertEqual(response.status_code, 403)

    def test_invalid_page_number(self):
        self.client.force_login(self.admin, backend="django.contrib.auth.backends.ModelBackend")
        with patch("appointments.views.CAPACITY_PAGE_SIZE", 1):
            self.assertEqual(self.client.get(reverse("capacity"), {"page": "invalid"}).context["page_obj"].number, 1)
            self.assertEqual(self.client.get(reverse("capacity"), {"page": 99}).context["page_obj"].number, 3)
