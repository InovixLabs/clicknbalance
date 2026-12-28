# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

import frappe

from erpnext.accounts.dashboard_chart_source.account_balance_timeline.account_balance_timeline import get
from erpnext.tests.utils import ERPNextTestSuite


class TestAccountBalanceTimeline(ERPNextTestSuite):
	def test_chart_without_an_account_is_no_error_and_is_not_kept(self):
		chart = frappe.get_doc(
			doctype="Dashboard Chart",
			chart_name="Test Balance",
			chart_type="Custom",
			source="Account Balance Timeline",
			timespan="Last Year",
			time_interval="Monthly",
			filters_json="{}",
		).insert()
		self.addCleanup(frappe.cache.delete_value, f"chart-data:{chart.name}")

		def ask(**filters):
			return get(chart_name=chart.name, filters=frappe.as_json(filters))

		self.assertIn("company", ask()["not_set_up"])
		data = ask(company="_Test Company")
		self.assertIn("_Test Company", data["not_set_up"])
		self.assertEqual((data["labels"], data["datasets"]), ([], []))

		# filled as soon as an account is chosen
		data = ask(company="_Test Company", account="Cash - _TC")
		self.assertNotIn("not_set_up", data)
		self.assertEqual(data["datasets"][0]["name"], "Cash - _TC")
