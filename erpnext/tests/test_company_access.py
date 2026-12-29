# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

import json
from types import SimpleNamespace
from unittest.mock import patch

import frappe

from erpnext.setup import company_access, company_people
from erpnext.setup.page.companies import companies as companies_page
from erpnext.tests.utils import ERPNextTestSuite

ONE = "_Test Company"
OTHER = "_Test Company 1"


class TestCompanyAccess(ERPNextTestSuite):
	def setUp(self):
		company_access.create_owner_role()
		self.owner = self.make_person("access.owner@example.com", company_access.OWNER_PROFILE, ONE)
		self.clerk = self.make_person("access.clerk@example.com", "Sales", ONE)
		self.stranger = self.make_person("access.stranger@example.com", company_access.OWNER_PROFILE, OTHER)

	def make_person(self, email, profile, company):
		return company_people.create_person(email, "Access Test", profile, [company], False)["user"]

	def make_customer(self, name):
		return frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": name,
				"customer_group": "_Test Customer Group",
				"territory": "_Test Territory",
			}
		).insert()

	def keep_apart(self):
		frappe.db.set_single_value("Global Defaults", "keep_companies_apart", 1)

	# who is limited

	def test_people_are_limited_to_their_company(self):
		self.assertEqual(company_access.get_companies(self.owner), (ONE,))
		self.assertIsNone(company_access.get_companies("Administrator"))
		self.assertFalse(company_access.is_administrator(self.owner))
		with self.set_user(self.owner):
			self.assertEqual(frappe.get_list("Company", pluck="name"), [ONE])

	def test_the_limit_includes_subsidiaries(self):
		user = self.make_person("access.group@example.com", "Accounts", "_Test Company 3")
		parents = {
			row.name: row.parent_company for row in frappe.get_all("Company", ["name", "parent_company"])
		}
		children = [name for name, parent in parents.items() if parent == "_Test Company 3"]
		self.assertTrue(children)
		self.assertTrue(set(children) <= set(company_access.get_companies(user)))

	def test_nobody_limited_becomes_a_system_manager(self):
		user = frappe.get_doc("User", self.clerk)
		user.set("role_profiles", [])
		user.append("roles", {"role": "System Manager"})
		self.assertRaises(frappe.ValidationError, user.save)

		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": "access.manager@example.com",
				"first_name": "Manager",
				"send_welcome_email": 0,
				"roles": [{"role": "System Manager"}],
			}
		).insert()
		self.assertRaises(frappe.ValidationError, company_access.limit_to_companies, manager.name, [ONE])

	def test_someone_with_every_role_is_an_administrator(self):
		"""As the setup wizard makes the first user."""
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": "access.everything@example.com",
				"first_name": "Everything",
				"send_welcome_email": 0,
				"roles": [{"role": "System Manager"}, {"role": company_access.OWNER_ROLE}],
			}
		).insert()
		self.assertTrue(company_access.is_administrator(user.name))
		self.assertNotIn(company_access.OWNER_ROLE, frappe.get_roles(user.name))

	# records

	def test_new_customers_belong_to_the_company_of_the_person(self):
		with self.set_user(self.clerk):
			customer = self.make_customer("Access Customer")
		self.assertEqual(customer.restrict_to_companies, 1)
		self.assertEqual([row.company for row in customer.allowed_companies], [ONE])
		with self.set_user(self.owner):
			self.assertTrue(frappe.get_list("Customer", {"name": customer.name}))
		with self.set_user(self.stranger):
			self.assertFalse(frappe.get_list("Customer", {"name": customer.name}))
			self.assertFalse(frappe.has_permission("Customer", "read", customer.name))

	def test_records_without_a_company_stay_with_the_company_that_made_them(self):
		with self.set_user(self.owner):
			group = frappe.get_doc(
				{
					"doctype": "Item Group",
					"item_group_name": "Access Group",
					"parent_item_group": "All Item Groups",
				}
			).insert()
		with self.set_user(self.stranger):
			self.assertFalse(frappe.get_list("Item Group", {"name": group.name}))
			self.assertFalse(group.has_permission("read"))
			self.assertTrue(frappe.get_list("Item Group", {"name": "_Test Item Group"}))
			self.assertFalse(frappe.has_permission("Item Group", "delete", "_Test Item Group"))
			self.assertFalse(frappe.has_permission("Territory", "write", "_Test Territory"))

	def test_records_of_deleted_people_are_not_shared(self):
		frappe.db.set_value("Item Group", "_Test Item Group", "owner", "nobody@example.com")
		with self.set_user(self.stranger):
			self.assertFalse(frappe.get_list("Item Group", {"name": "_Test Item Group"}))
			self.assertFalse(frappe.has_permission("Item Group", "read", "_Test Item Group"))

	def test_people_see_people_of_their_company_only(self):
		with self.set_user(self.owner):
			names = frappe.get_list("User", pluck="name")
			self.assertIn(self.clerk, names)
			self.assertNotIn(self.stranger, names)
			self.assertFalse(frappe.has_permission("User", "read", self.stranger))
			self.assertFalse(frappe.has_permission("User", "write", self.clerk))
			self.assertTrue(frappe.has_permission("User", "write", self.owner))

	def test_shared_records_show_the_rows_of_the_own_company(self):
		mode = self.make_mode_of_payment()
		with self.set_user(self.owner):
			doc = frappe.client.get("Mode of Payment", mode)
			self.assertEqual([row["company"] for row in doc["accounts"]], [ONE])
			rows = frappe.get_list(
				"Mode of Payment", filters={"name": mode}, fields=["name", "accounts.company as company"]
			)
			self.assertEqual([row.company for row in rows], [ONE])
			rows = frappe.get_list(
				"Mode of Payment Account",
				filters={"parent": mode},
				fields=["company"],
				parent_doctype="Mode of Payment",
			)
			self.assertEqual([row.company for row in rows], [ONE])

	def test_people_change_the_rows_of_their_company_only(self):
		mode = self.make_mode_of_payment()
		with self.set_user(self.owner):
			doc = frappe.get_doc("Mode of Payment", mode)
			doc.accounts = []
			doc.append("accounts", {"company": ONE, "default_account": "_Test Bank - _TC"})
			doc.save()
			doc.enabled = 0
			self.assertRaises(frappe.PermissionError, doc.save)
		accounts = frappe.get_all(
			"Mode of Payment Account", {"parent": mode}, ["company", "default_account"], as_list=True
		)
		self.assertEqual(
			dict(accounts),
			{ONE: "_Test Bank - _TC", OTHER: self.other_account},
		)

	def make_mode_of_payment(self):
		self.other_account = frappe.db.get_value(
			"Account", {"company": OTHER, "account_type": "Cash", "is_group": 0}
		)
		return (
			frappe.get_doc(
				{
					"doctype": "Mode of Payment",
					"mode_of_payment": "Access Mode",
					"type": "Cash",
					"accounts": [
						{"company": ONE, "default_account": "_Test Cash - _TC"},
						{"company": OTHER, "default_account": self.other_account},
					],
				}
			)
			.insert()
			.name
		)

	def test_every_shared_table_hides_the_rows_of_others(self):
		"""A new shared record with a row for each company needs both hooks, or nobody but one company can open it."""
		classes = frappe.get_hooks("extend_doctype_class")
		for doctype in frappe.get_all(
			"DocType", {"istable": 0, "issingle": 0, "module": ("in", self.get_modules())}, pluck="name"
		):
			meta = frappe.get_meta(doctype)
			if [f for f in company_access.get_company_fields(meta) if f != "represents_company"]:
				continue
			for table, field in company_access.get_company_tables(meta).items():
				with self.subTest(doctype=doctype, table=table):
					child = frappe.get_meta(meta.get_field(table).options)
					self.assertTrue(child.get_field(field).ignore_user_permissions)
					self.assertIn("erpnext.setup.company_access.CompanyRows", classes.get(doctype, []))

	def get_modules(self):
		return frappe.get_all("Module Def", {"app_name": "erpnext"}, pluck="name")

	def test_settings_of_the_site_are_for_the_administrator(self):
		with self.set_user(self.owner):
			for doctype in ("Accounts Settings", "Stock Settings", "Selling Settings", "Global Defaults"):
				with self.subTest(doctype=doctype):
					self.assertFalse(frappe.has_permission(doctype, "write"))
		self.assertTrue(frappe.has_permission("Accounts Settings", "write"))

	def test_people_share_within_their_company(self):
		with self.set_user(self.clerk):
			customer = self.make_customer("Access Shared Customer")
			self.assertRaises(
				frappe.PermissionError, frappe.share.add, "Customer", customer.name, self.stranger
			)
			self.assertRaises(frappe.PermissionError, frappe.share.add, "Customer", customer.name, everyone=1)

	# requests

	def request(self, path="/api/method/x", **form):
		frappe.local.request = SimpleNamespace(path=path, method="POST", query_string=b"")
		frappe.local.form_dict = frappe._dict(form)
		frappe.local.is_ajax = True
		self.addCleanup(self.end_request)
		company_access.check_request()

	def end_request(self):
		frappe.local.request = None
		frappe.local.form_dict = frappe._dict()

	def test_requests_about_another_company_are_refused(self):
		account = frappe.db.get_value("Account", {"company": OTHER, "is_group": 0})
		with self.set_user(self.owner):
			self.request(company=ONE)
			for form in (
				{"company": OTHER},
				{"filters": json.dumps({"company": [ONE, OTHER]})},
				{"doc": json.dumps({"doctype": "Payment Reconciliation", "company": OTHER})},
				{"account": account},
			):
				with self.subTest(form=form):
					self.assertRaises(frappe.PermissionError, self.request, **form)
		self.request(company=OTHER)

	def test_a_report_starts_with_the_own_company(self):
		with self.set_user(self.owner):
			self.request("/api/method/frappe.desk.query_report.run", filters="{}")
			self.assertEqual(json.loads(frappe.form_dict.filters), {"company": ONE})

	def test_nobody_gets_in_without_a_company(self):
		frappe.db.delete("User Permission", {"user": ("in", [self.owner, self.clerk])})
		company_access.clear_limits()
		with self.set_user(self.owner):
			self.assertRaises(company_access.NoCompany, self.request)
		with self.set_user(self.clerk):
			self.request()
			self.keep_apart()
			self.assertRaises(company_access.NoCompany, self.request)

	def test_people_of_a_suspended_company_are_stopped(self):
		companies_page.suspend_company(ONE, "Not paid")
		with self.set_user(self.owner):
			self.assertRaises(company_access.NoCompany, self.request)
			self.request("/logout")
		with self.set_user(self.stranger):
			self.request()
		companies_page.reactivate_company(ONE)
		with self.set_user(self.owner):
			self.request()

	def test_owners_do_not_suspend_or_add_companies(self):
		with self.set_user(self.owner):
			self.assertRaises(frappe.PermissionError, companies_page.suspend_company, ONE)
			self.assertRaises(frappe.PermissionError, companies_page.get_overview)
			self.assertRaises(frappe.PermissionError, companies_page.open_company, OTHER)
			company = frappe.get_doc(
				{
					"doctype": "Company",
					"company_name": "Access Company",
					"abbr": "AC",
					"default_currency": "INR",
				}
			)
			self.assertRaises(frappe.PermissionError, company.insert)

	# start pages

	@patch("frappe.is_setup_complete", return_value=True)
	def test_start_pages(self, _is_setup_complete):
		self.assertEqual(company_access.get_start_page(), company_access.COMPANIES_PAGE)
		for user, page in ((self.owner, company_access.HOME), (self.clerk, "/desk/sales")):
			with self.set_user(user):
				self.assertEqual(company_access.get_start_page(), page)

	# keeping apart

	def test_the_first_company_keeps_what_was_there(self):
		self.keep_apart()
		person = company_people.create_person("access.old@example.com", "Old", "Sales", [ONE], False)["user"]
		frappe.db.delete("User Permission", {"user": person})
		company_access.clear_limits()
		customer = self.make_customer("Access Old Customer")
		frappe.db.set_value("Customer", customer.name, "restrict_to_companies", 0)

		company_access.give_unassigned_records(ONE)
		company_access.give_unassigned_people(ONE)

		self.assertFalse(frappe.db.exists("Customer", {"restrict_to_companies": 0}))
		self.assertEqual(
			[row.company for row in frappe.get_doc("Customer", customer.name).allowed_companies],
			company_access.get_group(ONE),
		)
		self.assertEqual(company_access.get_companies(person)[0], ONE)

	# my staff

	def test_owners_manage_their_own_people_only(self):
		with self.set_user(self.owner):
			staff = company_people.get_staff()
			names = {person.name for person in staff["people"]}
			self.assertTrue({self.owner, self.clerk} <= names)
			self.assertNotIn(self.stranger, names)

			added = company_people.add_person(
				"access.new@example.com", "New Person", "Accounts", send_email=0
			)
			self.assertEqual(company_access.get_companies(added["user"]), (ONE,))
			company_people.change_person(added["user"], profile="Purchase", enabled=0)
			self.assertEqual(frappe.db.get_value("User", added["user"], "enabled"), 0)
			self.assertIn("Purchase Manager", frappe.get_roles(added["user"]))
			self.assertNotIn("Accounts Manager", frappe.get_roles(added["user"]))

			self.assertRaises(frappe.PermissionError, company_people.change_person, self.stranger, enabled=0)
			self.assertRaises(frappe.PermissionError, company_people.get_password_link, self.stranger)
			self.assertRaises(
				frappe.PermissionError,
				company_people.add_person,
				"access.new2@example.com",
				"New",
				"Sales",
				json.dumps([OTHER]),
			)
		with self.set_user(self.clerk):
			self.assertRaises(frappe.PermissionError, company_people.get_staff)

	def test_profiles_that_reach_further_are_not_offered(self):
		frappe.get_doc(
			{"doctype": "Role Profile", "role_profile": "Access All", "roles": [{"role": "System Manager"}]}
		).insert()
		with self.set_user(self.owner):
			self.assertNotIn("Access All", company_people.get_profiles())
			self.assertRaises(
				frappe.PermissionError,
				company_people.add_person,
				"access.new3@example.com",
				"New",
				"Access All",
			)
