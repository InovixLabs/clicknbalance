# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

from unittest.mock import patch

import frappe
from frappe.utils import add_days, today

from erpnext.setup import site_plan
from erpnext.setup.module_switches import get_hidden_modules, get_switched_off
from erpnext.tests.utils import ERPNextTestSuite


def with_plan(**plan):
	return patch.dict(frappe.conf, {"site_plan": {"name": "Test", "modules": None, **plan}})


def make_user(email, role="Accounts User", **values):
	return frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": "Plan",
			"send_welcome_email": 0,
			"roles": [{"role": role}],
			**values,
		}
	).insert()


class TestSitePlan(ERPNextTestSuite):
	def test_user_limit(self):
		with with_plan(max_users=site_plan.count_users() + 1):
			first = make_user("plan-1@example.com")
			self.assertRaises(frappe.ValidationError, make_user, "plan-2@example.com")

			# these take no place
			disabled = make_user("plan-3@example.com", enabled=0)
			portal = make_user("plan-4@example.com", role="Customer")

			disabled.enabled = 1
			self.assertRaises(frappe.ValidationError, disabled.save)
			portal.append("roles", {"role": "Accounts User"})
			self.assertRaises(frappe.ValidationError, portal.save)

			# who has a place can still be changed, and gives it back when disabled
			first.reload()
			first.last_name = "Changed"
			first.save()
			first.enabled = 0
			first.save()
			disabled.reload()
			disabled.enabled = 1
			disabled.save()

	def test_a_smaller_plan_keeps_the_users(self):
		user = make_user("plan-5@example.com")
		with with_plan(max_users=1):
			user.reload()
			user.last_name = "Changed"
			user.save()

	def test_company_limit(self):
		company = frappe.new_doc("Company", company_name="_Test Plan", abbr="_TPL", default_currency="BDT")
		company.country = "Bangladesh"
		with with_plan(max_companies=site_plan.count_companies()):
			self.assertRaises(frappe.ValidationError, company.insert)

	def test_no_plan_has_no_limits(self):
		make_user("plan-6@example.com")
		self.assertEqual(site_plan.get_switches_not_in_plan(["sales"]), set())

	def test_modules_not_in_the_plan_are_off(self):
		# the customer's own switches are all on
		with with_plan(modules=["sales", "accounts"]):
			off = get_switched_off()
			self.assertIn("stock", off)
			self.assertIn("crm", off)
			self.assertNotIn("sales", off)
			self.assertIn("Stock", get_hidden_modules())
		with with_plan(modules=[]):
			self.assertIn("sales", get_switched_off())

	def test_suspended_site_answers_with_a_page(self):
		with with_plan(suspended=1, suspended_because="<b>Unpaid</b>", support_contact="Call us"):
			with patch.object(frappe.local, "request", frappe._dict(path="/desk"), create=True):
				frappe.local.is_ajax = False
				with self.assertRaises(site_plan.SiteSuspended) as stopped:
					site_plan.stop_if_suspended()
			page = stopped.exception.response.get_data(as_text=True)
			self.assertIn("&lt;b&gt;Unpaid&lt;/b&gt;", page)
			self.assertIn("Call us", page)

			with patch.object(frappe.local, "request", frappe._dict(path="/api/method/x"), create=True):
				with self.assertRaises(site_plan.SiteSuspended) as stopped:
					site_plan.stop_if_suspended()
			self.assertEqual(stopped.exception.response.mimetype, "application/json")

		with with_plan(suspended=0):
			site_plan.stop_if_suspended()

	def test_trial_notice(self):
		for days, shown in ((3, True), (0, True), (20, False)):
			boot = frappe._dict()
			with with_plan(trial_ends_on=add_days(today(), days), trial_notice_days=7):
				site_plan.add_to_boot(boot)
			self.assertEqual(boot.site_plan.get("trial_days_left"), days if shown else None)
