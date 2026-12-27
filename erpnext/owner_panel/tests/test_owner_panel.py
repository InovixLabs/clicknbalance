# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.utils import add_days, today

from erpnext.owner_panel import customer_emails, provisioning
from erpnext.owner_panel.access import MODULE, ROLE
from erpnext.owner_panel.legal import get_legal_links
from erpnext.owner_panel.setup import make_owner_site, sync_plan_modules
from erpnext.setup.module_switches import PARTS, SECTIONS
from erpnext.tests.utils import ERPNextTestSuite
from erpnext.www import privacy, signup, terms

SIGNUP = {
	"organization": "Rupali Stores",
	"web_address": "rupali",
	"contact_name": "Rupa Akter",
	"email": "Rupa@Example.com",
	"password": "quiet-River-2041",
	"country": "Bangladesh",
	"plan": "_Test Plan",
}


class OwnerPanelTestCase(ERPNextTestSuite):
	def setUp(self):
		conf = {"is_owner_site": 1, "owner_panel_db_password": "secret"}
		patcher = patch.dict(frappe.conf, conf)
		patcher.start()
		self.addCleanup(patcher.stop)

		# no test may touch another site
		runner = patch.object(provisioning, "run_tasks", side_effect=self.run_tasks)
		runner.start()
		self.addCleanup(runner.stop)
		enqueue = patch.object(frappe, "enqueue")
		enqueue.start()
		self.addCleanup(enqueue.stop)
		self.tasks = []
		self.failure = None

		make_owner_site("customers.example.com")
		self.plan = frappe.get_doc(
			{
				"doctype": "Site Plan",
				"plan_name": "_Test Plan",
				"trial_days": 10,
				"max_users": 5,
				"all_modules": 0,
				"modules": [{"module": "crm"}],
			}
		).insert()

	def run_tasks(self, tasks, timeout=None):
		self.tasks += tasks
		if self.failure:
			return [{"ok": False, "error": self.failure} for _task in tasks]
		return [{"ok": True, "users_used": 2} if task["task"] == "usage" else {"ok": True} for task in tasks]

	@contextmanager
	def catch_emails(self):
		"""Gives a function that returns the subjects since it was called last."""
		with (
			patch.object(provisioning, "can_send_email", return_value=True),
			patch.object(frappe, "sendmail") as sendmail,
		):

			def subjects():
				found = [call.kwargs["subject"] for call in sendmail.call_args_list]
				sendmail.reset_mock()
				return found

			yield subjects

	def sign_up(self, **values):
		return signup.sign_up(**{**SIGNUP, **values})["key"]

	def make_customer(self):
		self.sign_up()
		with patch.object(frappe.db, "commit"), patch.object(frappe.db, "rollback"):
			provisioning.create_customer_site("rupali")
		return frappe.get_doc("Customer Site", "rupali")


class TestOwnerPanel(OwnerPanelTestCase):
	def test_every_switch_has_a_plan_module(self):
		self.assertEqual(set(frappe.get_all("Plan Module", pluck="name")), {*SECTIONS, *PARTS})
		sync_plan_modules()

	def test_a_part_brings_its_section(self):
		self.assertEqual({row.module for row in self.plan.modules}, {"crm", "sales"})

	def test_sign_up_creates_the_site_with_the_plan(self):
		customer = self.make_customer()
		self.assertEqual(customer.status, "Trial")
		self.assertEqual(str(customer.trial_ends_on), add_days(today(), 10))
		self.assertEqual(customer.site_url, "https://rupali.customers.example.com")
		self.assertEqual(customer.email, "rupa@example.com")

		create = self.tasks[0]
		self.assertEqual(create["site"], "rupali.customers.example.com")
		self.assertEqual(create["password"], SIGNUP["password"])
		self.assertEqual(create["site_plan"]["max_users"], 5)
		self.assertEqual(create["site_plan"]["modules"], ["crm", "sales"])
		self.assertEqual(signup.get_progress(customer.signup_key)["state"], "ready")

		# the password is not kept
		self.assertFalse(customer.get_password("password", raise_exception=False))
		self.assertFalse(customer.password)

	def test_failed_creation_can_be_tried_again(self):
		self.failure = "No space left"
		customer = self.make_customer()
		self.assertEqual((customer.status, customer.error), ("Failed", "No space left"))
		self.assertEqual(signup.get_progress(customer.signup_key)["state"], "failed")

		self.failure = None
		customer.try_again()
		with patch.object(frappe.db, "commit"):
			provisioning.create_customer_site("rupali")
		self.assertEqual(self.tasks[1]["password"], SIGNUP["password"])
		customer.reload()
		self.assertEqual((customer.status, customer.error), ("Trial", None))

	def test_made_password_is_shown_once(self):
		self.sign_up()
		frappe.utils.password.remove_encrypted_password("Customer Site", "rupali", "password")
		with patch.object(frappe.db, "commit"):
			provisioning.create_customer_site("rupali")
		customer = frappe.get_doc("Customer Site", "rupali")
		self.assertEqual(customer.show_password(), self.tasks[0]["password"])
		self.assertIsNone(customer.show_password())

	def test_addresses(self):
		self.sign_up()
		for address in ("rupali", "admin", "a", "-abc", "abc-", "a b", "a.b", "../etc", "", "x" * 41):
			self.assertFalse(signup.check_address(address)["free"], address)
			self.assertRaises(frappe.ValidationError, self.sign_up, web_address=address)
		self.assertTrue(signup.check_address("Rupali-2")["free"])

	def test_sign_up_checks(self):
		for wrong in (
			{"password": "12345678"},
			{"email": "nobody"},
			{"plan": "Missing"},
			{"organization": " "},
		):
			self.assertRaises(frappe.ValidationError, self.sign_up, **wrong)

		settings = frappe.get_doc("Owner Panel Settings")
		settings.max_sites = 1
		settings.save()
		self.sign_up()
		self.assertRaises(frappe.ValidationError, self.sign_up, web_address="second")

	def test_email_is_confirmed_first(self):
		settings = frappe.get_doc("Owner Panel Settings")
		settings.verify_email = 1
		with patch.object(provisioning, "can_send_email", return_value=True):
			settings.save()
		with patch.object(frappe, "sendmail") as sendmail:
			key = self.sign_up()
		self.assertEqual(signup.get_progress(key)["state"], "email")
		customer = frappe.get_doc("Customer Site", "rupali")
		self.assertIn(customer.email_key, sendmail.call_args.kwargs["args"]["button"][1])

		self.assertRaises(frappe.ValidationError, signup.confirm_email, "wrong")
		signup.confirm_email(customer.email_key)
		self.assertEqual(signup.get_progress(key)["state"], "creating")
		# the link works once
		self.assertRaises(frappe.ValidationError, signup.confirm_email, customer.email_key)

	def test_trial_ends(self):
		customer = self.make_customer()
		customer.db_set("trial_ends_on", today())
		provisioning.end_trials()
		self.assertEqual(customer.reload().status, "Trial")

		customer.db_set("trial_ends_on", add_days(today(), -1))
		provisioning.end_trials()
		self.assertEqual(customer.reload().status, "Suspended")
		provisioning.apply_plans([customer.name])
		self.assertEqual(self.tasks[-1]["site_plan"]["suspended"], 1)

		self.assertRaises(frappe.ValidationError, customer.reactivate, add_days(today(), -1))
		customer.reactivate()
		self.assertEqual((customer.status, customer.trial_ends_on), ("Active", None))

	def test_customers_hear_about_their_site(self):
		with self.catch_emails() as subjects:
			customer = self.make_customer()
			self.assertEqual(subjects(), ["Welcome to ClickNBalance: your site is ready"])

			customer.db_set({"trial_ends_on": add_days(today(), 3), "ready_on": add_days(today(), -7)})
			provisioning.remind_of_trial_end()
			provisioning.remind_of_trial_end()
			self.assertEqual(len(subjects()), 1)

			customer.db_set("trial_ends_on", add_days(today(), -1))
			provisioning.end_trials()
			self.assertEqual(subjects(), ["Your ClickNBalance trial has ended"])

			customer.reload().reactivate(add_days(today(), 5))
			self.assertEqual(subjects(), ["Your ClickNBalance site is open again"])
			customer.reactivate()
			self.assertEqual(subjects(), ["Welcome as a ClickNBalance customer"])
			customer.suspend("Unpaid <invoice>")
			self.assertEqual(subjects(), ["Your ClickNBalance site is suspended"])
			customer.remove_site("rupali")
			provisioning.remove_customer_site("rupali")
			self.assertEqual(subjects(), ["Your ClickNBalance site is closed"])

	def test_reminder_waits_for_the_second_half_of_a_short_trial(self):
		customer = self.make_customer()
		with self.catch_emails() as subjects:
			customer.db_set({"trial_ends_on": add_days(today(), 4), "ready_on": today()})
			provisioning.remind_of_trial_end()
			self.assertEqual(subjects(), [])
			customer.db_set("ready_on", add_days(today(), -4))
			provisioning.remind_of_trial_end()
			self.assertEqual(len(subjects()), 1)

	def test_emails_about_the_site_can_be_switched_off(self):
		customer = self.make_customer()
		frappe.db.set_single_value("Owner Panel Settings", "email_customers", 0)
		with self.catch_emails() as subjects:
			customer.suspend()
			self.assertEqual(subjects(), [])

	def test_what_an_email_says(self):
		customer = self.make_customer()
		customer.organization = "Rupa & <b>Sons</b>"
		customer.status_reason = "Unpaid"
		frappe.db.set_single_value("Owner Panel Settings", "support_contact", "Call 0171, help@example.com")
		queued = []
		with (
			patch.object(provisioning, "can_send_email", return_value=True),
			patch.object(frappe, "sendmail", side_effect=lambda **email: queued.append(email)),
		):
			customer_emails.send_suspended(customer)
		email = queued[0]
		self.assertEqual(email["reply_to"], "help@example.com")
		html = frappe.get_template("templates/emails/customer_site.html").render(email["args"])
		self.assertIn("Rupa &amp; &lt;b&gt;Sons&lt;/b&gt;", html)
		self.assertIn("Reason: Unpaid", html)
		self.assertIn("help@example.com", html)
		self.assertIn("InovixLabs", html)

	def test_legal_pages(self):
		settings = frappe.get_doc("Owner Panel Settings")
		self.assertIn("[country]", settings.terms_text)
		self.assertEqual(get_legal_links(), [])
		with self.set_user("Guest"):
			self.assertRaises(frappe.PageDoesNotExistError, terms.get_context, frappe._dict())
		self.assertTrue(terms.get_context(frappe._dict()).draft)

		settings.show_legal_pages = 1
		self.assertRaisesRegex(frappe.ValidationError, r"\[country\]", settings.save)
		settings.reload()
		settings.show_legal_pages = 1
		settings.terms_text = "<p>Our terms</p>"
		settings.privacy_text = "<p>Our policy</p>"
		settings.save()
		with self.set_user("Guest"):
			self.assertEqual(terms.get_context(frappe._dict()).text, "<p>Our terms</p>")
			self.assertFalse(privacy.get_context(frappe._dict()).draft)

		self.assertRaises(frappe.ValidationError, self.sign_up)
		self.sign_up(accept_terms="1")
		self.assertTrue(frappe.db.get_value("Customer Site", "rupali", "terms_accepted_on"))

	def test_own_limits(self):
		customer = self.make_customer()
		customer.update({"own_limits": 1, "max_users": 50, "all_modules": 1})
		customer.save()
		limits = provisioning.get_site_plan_of(customer)
		self.assertEqual((limits["max_users"], limits["modules"]), (50, None))

	def test_remove_site(self):
		customer = self.make_customer()
		self.assertRaises(frappe.ValidationError, customer.delete)
		self.assertRaises(frappe.ValidationError, customer.remove_site, "wrong")
		customer.reload()
		customer.remove_site("rupali")
		provisioning.remove_customer_site("rupali")
		self.assertEqual(self.tasks[-1]["task"], "remove")
		customer.reload().delete()


class TestCustomerSitesHaveNoOwnerPanel(OwnerPanelTestCase):
	"""The same records and code, on a site that is not the owner's."""

	def setUp(self):
		super().setUp()
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": "customer-admin@example.com",
				"first_name": "Admin",
				"send_welcome_email": 0,
				"roles": [{"role": "System Manager"}, {"role": ROLE}],
			}
		).insert()
		self.sign_up()
		self.user = user.name
		frappe.conf["is_owner_site"] = 0

	def test_records_are_closed(self):
		with self.set_user(self.user):
			for doctype in ("Customer Site", "Site Plan", "Plan Module"):
				self.assertEqual(frappe.get_list(doctype), [])
			for doctype, name in (
				("Customer Site", "rupali"),
				("Site Plan", "_Test Plan"),
				("Owner Panel Settings", "Owner Panel Settings"),
			):
				doc = frappe.get_doc(doctype, name)
				for ptype in ("read", "write", "delete"):
					self.assertFalse(doc.has_permission(ptype), (doctype, ptype))

		# not even without permission checks
		self.assertRaises(
			frappe.PermissionError, frappe.get_doc("Customer Site", "rupali").save, ignore_permissions=True
		)

	def test_number_cards_have_names_of_their_own(self):
		"""A card with the name of another module's card would take its place on every site."""
		names = [
			path.parent.name for path in Path(frappe.get_app_path("erpnext")).glob("*/number_card/*/*.json")
		]
		owner_panel = Path(frappe.get_module_path("Owner Panel"), "number_card").glob("*/*.json")
		for path in owner_panel:
			self.assertEqual(names.count(path.parent.name), 1, path.parent.name)

	def test_menu_has_no_owner_panel(self):
		self.assertIn(MODULE, frappe.get_doc("User", self.user).get_blocked_modules())
		frappe.conf["is_owner_site"] = 1
		self.assertNotIn(MODULE, frappe.get_doc("User", self.user).get_blocked_modules())

	def test_sign_up_page_does_not_exist(self):
		self.assertRaises(frappe.PageDoesNotExistError, self.sign_up, web_address="other")
		self.assertRaises(frappe.PageDoesNotExistError, signup.get_context, frappe._dict())
		self.assertRaises(frappe.PageDoesNotExistError, signup.check_address, "other")
		self.assertRaises(frappe.PageDoesNotExistError, terms.get_context, frappe._dict())
