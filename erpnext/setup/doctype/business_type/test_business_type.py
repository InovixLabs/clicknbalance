# Copyright (c) 2026, Inovix Labs and Contributors
# See license.txt

import frappe

from erpnext.setup import business_types
from erpnext.setup.business_types import READY_MADE, SWITCHES
from erpnext.setup.module_switches import get_switched_off
from erpnext.tests.utils import ERPNextTestSuite

COMPANY = "_Test Company"


class TestBusinessType(ERPNextTestSuite):
	def setUp(self):
		business_types.create_ready_made_types()
		business_types.set_switches(set(SWITCHES))

	def tearDown(self):
		super().tearDown()
		frappe.clear_cache()

	def everyone(self, *types, **others):
		"""The types of every company, with those of single companies on top."""
		return {
			company: list(others.get(frappe.scrub(company), types))
			for company in business_types.get_types_of_companies()
		}

	def choose(self, choice):
		"""What `apply` does, without saving every company."""
		business_types.set_switches(business_types.get_plan(choice)["on"])

	def test_every_switch_can_be_part_of_a_type(self):
		fields = {df.fieldname for df in frappe.get_meta("Business Type").fields if df.fieldtype == "Check"}
		self.assertEqual(fields, set(SWITCHES))
		for name, (_description, switches) in READY_MADE.items():
			with self.subTest(type=name):
				self.assertLessEqual(set(switches), set(SWITCHES))
				self.assertTrue(frappe.db.exists("Business Type", name))

	def test_a_part_comes_with_its_section(self):
		from erpnext.setup.module_switches import PARTS

		for name in READY_MADE:
			needed = business_types.get_needed_switches([name])
			for part in needed & set(PARTS):
				with self.subTest(type=name, part=part):
					self.assertIn(PARTS[part].section, needed)

	def test_only_what_the_type_needs_stays_on(self):
		self.choose(self.everyone("Retail"))
		off = get_switched_off()
		self.assertLessEqual({"manufacturing", "projects", "support", "crm"}, off)
		self.assertFalse({"sales", "stock", "point_of_sale", "accounts"} & off)

	def test_several_types_are_added_up(self):
		self.choose(self.everyone("Trading", "Retail", "Manufacturing", "Services"))
		self.assertEqual(get_switched_off(), set())

	def test_a_module_stays_while_one_company_needs_it(self):
		self.choose(self.everyone("Retail", _test_company=["Manufacturing"]))
		off = get_switched_off()
		self.assertFalse({"manufacturing", "point_of_sale"} & off)
		self.assertIn("projects", off)

	def test_apply_saves_the_types_and_leaves_other_companies_alone(self):
		business_types.apply({COMPANY: ["Manufacturing", "Retail"]})
		types = business_types.get_types_of_companies()
		self.assertEqual(types.pop(COMPANY), ["Manufacturing", "Retail"])
		self.assertFalse(any(types.values()))

	def test_nothing_is_switched_off_while_a_company_has_no_type(self):
		choice = self.everyone("Retail", _test_company=[])
		plan = business_types.preview(choice)
		self.assertEqual(plan["switch_off"], [])
		self.assertEqual(plan["without_type"], [COMPANY])
		self.choose(choice)
		self.assertEqual(get_switched_off(), set())

	def test_preview_changes_nothing(self):
		plan = business_types.preview(self.everyone("Services"))
		self.assertIn("Stock", plan["switch_off"])
		self.assertEqual(get_switched_off(), set())

	def test_a_new_type_on_a_company_switches_on_only_what_it_needs(self):
		business_types.set_switches({"sales", "accounts"})
		company = frappe.get_doc("Company", COMPANY)
		company.append("business_types", {"business_type": "Retail"})
		company.save()
		off = get_switched_off()
		self.assertFalse({"sales", "stock", "point_of_sale"} & off)
		self.assertIn("manufacturing", off)

		# what the administrator switches off afterwards stays off
		business_types.set_switches({"sales", "accounts"})
		company.reload()
		company.save()
		self.assertIn("stock", get_switched_off())

	def test_users_can_change_and_add_types(self):
		frappe.get_doc(
			{"doctype": "Business Type", "business_type_name": "_Test Farm", "stock": 1, "sales": 1}
		).insert()
		self.choose(self.everyone("_Test Farm"))
		self.assertEqual(set(SWITCHES) - get_switched_off(), {"stock", "sales"})

		# an update does not bring back the original choices
		frappe.db.set_value("Business Type", "Retail", "point_of_sale", 0)
		business_types.create_ready_made_types()
		self.assertNotIn("point_of_sale", business_types.get_needed_switches(["Retail"]))

	def test_a_new_site_starts_with_what_was_chosen(self):
		business_types.set_up_new_site({"business_types": '["Services"]'})
		self.assertIn("stock", get_switched_off())
		self.assertNotIn("projects", get_switched_off())

		business_types.set_switches(set(SWITCHES))
		for args in (None, {}, {"business_types": []}, {"business_types": ["Unknown"]}):
			business_types.set_up_new_site(args)
			self.assertEqual(get_switched_off(), set())

	def test_only_who_may_change_module_settings(self):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": "business-type@example.com",
				"first_name": "Business Type",
				"send_welcome_email": 0,
				"roles": [{"role": "Accounts Manager"}],
			}
		).insert()
		with self.set_user(user.name):
			for method, args in (
				(business_types.get_companies, ()),
				(business_types.preview, ({},)),
				(business_types.apply, ({},)),
			):
				with self.subTest(method=method.__name__):
					self.assertRaises(frappe.PermissionError, method, *args)
