from contextlib import contextmanager

import frappe
from frappe.utils import nowdate

from erpnext.accounts.doctype.sales_invoice.test_sales_invoice import create_sales_invoice
from erpnext.buying.doctype.purchase_order.mapper import make_purchase_invoice
from erpnext.buying.doctype.purchase_order.test_purchase_order import create_purchase_order
from erpnext.selling.doctype.sales_order.mapper import make_sales_invoice
from erpnext.selling.doctype.sales_order.test_sales_order import make_sales_order
from erpnext.tests.utils import ERPNextTestSuite
from erpnext.utilities.simultaneous_changes import VoucherChangedError


class TestSimultaneousChanges(ERPNextTestSuite):
	"""Each test saves the first document while the second one, on another connection, has already begun."""

	def setUp(self):
		if frappe.db.db_type != "mariadb":
			self.skipTest("Other databases refuse the second document themselves")
		self.created = []

	def tearDown(self):
		frappe.db.rollback()
		created = list(reversed(self.created))
		for doctype, name in created:
			if frappe.db.get_value(doctype, name, "docstatus") == 0:
				frappe.delete_doc(doctype, name)
		for doctype, name in created:
			if frappe.db.get_value(doctype, name, "docstatus") == 1:
				frappe.get_doc(doctype, name).cancel()
		frappe.db.commit()  # nosemgrep
		super().tearDown()

	def add(self, doc):
		self.created.append((doc.doctype, doc.name))
		return doc

	@contextmanager
	def other_connection(self):
		one = frappe.local.db
		frappe.connect()
		try:
			yield
		finally:
			frappe.local.db.rollback()
			frappe.local.db.close()
			frappe.local.db = one

	def assert_second_is_stopped(self, first, second):
		frappe.db.commit()  # nosemgrep
		one = frappe.local.db
		with self.other_connection():
			other = frappe.local.db
			# without this setting of the database only our own check is left
			other.sql("set session innodb_snapshot_isolation = 0")
			second = frappe.get_doc(second.doctype, second.name)

			frappe.local.db = one
			first.submit()
			frappe.db.commit()  # nosemgrep

			frappe.local.db = other
			self.assertRaises(VoucherChangedError, second.submit)

	def test_sales_order_is_not_billed_twice(self):
		order = self.add(make_sales_order(qty=5))
		first, second = (self.add(make_sales_invoice(order.name).insert()) for _ in range(2))
		self.assert_second_is_stopped(first, second)
		self.assertEqual(frappe.db.get_value("Sales Order", order.name, "per_billed"), 100)

	def test_purchase_order_is_not_billed_twice(self):
		order = self.add(create_purchase_order(qty=5))
		invoices = []
		for number in ("1", "2"):
			invoice = make_purchase_invoice(order.name)
			invoice.bill_no = f"{order.name}-{number}"
			invoice.bill_date = nowdate()
			invoices.append(self.add(invoice.insert()))
		self.assert_second_is_stopped(*invoices)
		self.assertEqual(frappe.db.get_value("Purchase Order", order.name, "per_billed"), 100)

	def test_sales_do_not_pass_credit_limit_together(self):
		customer = frappe.get_doc(
			doctype="Customer",
			customer_name="_Test Simultaneous Credit",
			customer_group="_Test Customer Group",
			territory="_Test Territory",
			credit_limits=[{"company": "_Test Company", "credit_limit": 150}],
		)
		if not frappe.db.exists("Customer", customer.customer_name):
			customer.insert()
		first, second = (
			self.add(create_sales_invoice(customer=customer.customer_name, rate=100, do_not_submit=True))
			for _ in range(2)
		)
		self.assert_second_is_stopped(first, second)
		# on the next try it is over the limit
		self.assertRaisesRegex(
			frappe.ValidationError, "credit limit", frappe.get_doc("Sales Invoice", second.name).submit
		)
