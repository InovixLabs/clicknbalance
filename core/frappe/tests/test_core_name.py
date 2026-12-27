# Copyright (c) 2026, InovixLabs
# License: MIT. See LICENSE

import subprocess
import sys

import frappe
from frappe.tests import UnitTestCase


class TestCoreName(UnitTestCase):
	def test_both_names_are_the_same_modules(self):
		import clicknbalance_core.utils.data
		from clicknbalance_core.model.document import Document

		import clicknbalance_core
		import frappe.model.document
		import frappe.utils.data

		self.assertIs(clicknbalance_core, frappe)
		self.assertIs(sys.modules["clicknbalance_core.utils.data"], frappe.utils.data)
		self.assertIs(Document, frappe.model.document.Document)
		self.assertEqual(frappe.utils.data.__spec__.name, "frappe.utils.data")
		with self.assertRaises(ModuleNotFoundError):
			import clicknbalance_core.no_such_module

	def test_the_new_name_can_come_first(self):
		script = (
			"import clicknbalance_core.query_builder as new; import frappe.query_builder as old; "
			"assert new is old and old.__spec__.name == 'frappe.query_builder'"
		)
		subprocess.run([sys.executable, "-c", script], check=True)
