# Copyright (c) 2026, Inovix Labs and Contributors
# See license.txt

import frappe
from frappe.model.workflow import apply_workflow, get_transitions
from frappe.utils import today

from erpnext.accounts.doctype.payment_entry.test_payment_entry import create_payment_entry
from erpnext.buying.doctype.purchase_order.test_purchase_order import create_purchase_order
from erpnext.setup import approvals
from erpnext.tests.utils import ERPNextTestSuite

COMPANY = "_Test Company"
OTHER = "_Test Company 1"
CLERK, MANAGER, DIRECTOR = "clerk@approval.test", "manager@approval.test", "director@approval.test"
CLERK_ROLES = ("Purchase User", "Accounts User")


class TestApprovalRule(ERPNextTestSuite):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# the framework adds a column for the state, which cannot be rolled back
		for doctype in (row["document_type"] for row in approvals.READY_MADE):
			if not frappe.get_meta(doctype).has_field(approvals.STATE_FIELD):
				frappe.get_doc(
					{
						"doctype": "Custom Field",
						"dt": doctype,
						"fieldname": approvals.STATE_FIELD,
						"label": "Workflow State",
						"hidden": 1,
						"allow_on_submit": 1,
						"no_copy": 1,
						"fieldtype": "Link",
						"options": "Workflow State",
					}
				).insert()

	def setUp(self):
		if not frappe.db.exists("Role", "_Test Director"):
			frappe.get_doc({"doctype": "Role", "role_name": "_Test Director", "desk_access": 1}).insert()
		for doctype in ("Purchase Order", "Payment Entry"):
			frappe.permissions.add_permission(doctype, "_Test Director", 0)
			for right in ("write", "submit"):
				frappe.permissions.update_permission_property(doctype, "_Test Director", 0, right, 1)
		self.make_user(CLERK, *CLERK_ROLES)
		self.make_user(MANAGER, *CLERK_ROLES, "Purchase Manager", "Accounts Manager")
		self.make_user(DIRECTOR, *CLERK_ROLES, "_Test Director")

	def tearDown(self):
		super().tearDown()
		frappe.clear_cache()

	def make_user(self, email, *roles):
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": email.split("@")[0],
					"send_welcome_email": 0,
				}
			).insert()
		frappe.get_doc("User", email).add_roles(*roles)

	def make_rule(self, document_type="Purchase Order", steps=(("Purchase Manager", 1000),), **values):
		name = frappe.db.exists("Approval Rule", {"company": COMPANY, "document_type": document_type})
		rule = frappe.get_doc("Approval Rule", name) if name else frappe.new_doc("Approval Rule")
		rule.update(
			{
				"company": COMPANY,
				"document_type": document_type,
				"enabled": 1,
				"steps": [{"role": role, "above_amount": amount} for role, amount in steps],
				"conditions": [],
				**values,
			}
		)
		rule.amount_field = values.get(
			"amount_field", approvals.get_default_amount_field(frappe.get_meta(document_type))
		)
		return rule.save()

	def order(self, rate, user=CLERK):
		with self.set_user(user):
			return create_purchase_order(qty=1, rate=rate, do_not_submit=True)

	def act(self, doc, action, user):
		with self.set_user(user):
			doc = frappe.get_doc(doc.doctype, doc.name)
			apply_workflow(doc, action)
		return frappe.get_doc(doc.doctype, doc.name)

	def actions(self, doc, user):
		with self.set_user(user):
			return {row["action"] for row in get_transitions(frappe.get_doc(doc.doctype, doc.name))}

	def submit(self, doc, user):
		with self.set_user(user):
			frappe.get_doc(doc.doctype, doc.name).submit()

	def test_every_company_has_rules_that_are_off(self):
		company = frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": "_Test Approval Company",
				"abbr": "_TAC",
				"default_currency": "INR",
				"country": "India",
			}
		).insert()
		rules = frappe.get_all(
			"Approval Rule", {"company": company.name}, ["document_type", "enabled", "name"]
		)
		self.assertEqual(
			{rule.document_type for rule in rules}, {row["document_type"] for row in approvals.READY_MADE}
		)
		self.assertFalse(any(rule.enabled for rule in rules))
		self.assertFalse(frappe.db.exists("Workflow", {"name": ("in", [rule.name for rule in rules])}))

		company.delete()
		self.assertFalse(frappe.db.exists("Approval Rule", {"company": company.name}))

	def test_ready_made_rules_can_be_switched_on_as_they_are(self):
		approvals.create_ready_made_rules(COMPANY)
		for name in frappe.get_all("Approval Rule", {"company": COMPANY}, pluck="name"):
			with self.subTest(rule=name):
				rule = frappe.get_doc("Approval Rule", name)
				rule.enabled = 1
				rule.save()
				self.assertTrue(frappe.db.get_value("Workflow", name, "is_active"))

	def test_nothing_changes_while_the_rule_is_off(self):
		self.make_rule(enabled=0)
		order = self.order(5000)
		self.assertFalse(order.get(approvals.STATE_FIELD))
		self.submit(order, CLERK)

	def test_small_documents_are_submitted_as_usual(self):
		self.make_rule()
		order = self.order(1000)
		self.assertFalse(order.get(approvals.STATE_FIELD))
		self.submit(order, CLERK)
		self.assertEqual(frappe.db.get_value("Purchase Order", order.name, "docstatus"), 1)

	def test_large_documents_wait_for_the_approver(self):
		self.make_rule()
		order = self.order(1001)
		self.assertRaisesRegex(frappe.ValidationError, "needs approval by", self.submit, order, CLERK)

		self.assertEqual(self.actions(order, CLERK), {"Send for Approval"})
		order = self.act(order, "Send for Approval", CLERK)
		self.assertEqual(order.workflow_state, "Waiting for Purchase Manager")
		self.assertEqual(self.actions(order, CLERK), {"Take Back"})
		self.assertEqual(self.actions(order, MANAGER), {"Approve", "Reject"})
		self.assertRaisesRegex(frappe.ValidationError, "needs approval by", self.submit, order, CLERK)

		order = self.act(order, "Approve", MANAGER)
		self.assertEqual((order.docstatus, order.workflow_state), (1, "Approved"))

	def test_rejected_documents_can_be_sent_again(self):
		self.make_rule()
		order = self.act(self.order(2000), "Send for Approval", CLERK)
		order = self.act(order, "Reject", MANAGER)
		self.assertEqual((order.docstatus, order.workflow_state), (0, "Rejected"))
		self.assertRaises(frappe.ValidationError, self.submit, order, CLERK)
		order = self.act(order, "Send for Approval", CLERK)
		self.assertEqual(self.waiting(order), ["Waiting for Purchase Manager"])

	def waiting(self, doc):
		return frappe.get_all(
			"Workflow Action",
			{"reference_doctype": doc.doctype, "reference_name": doc.name, "status": "Open"},
			pluck="workflow_state",
		)

	def test_only_documents_that_wait_are_on_the_list(self):
		self.make_rule(steps=(("Purchase Manager", 1000), ("_Test Director", 10000)))
		order = self.order(20000)
		self.assertEqual(self.waiting(order), [])
		order = self.act(order, "Send for Approval", CLERK)
		self.assertEqual(self.waiting(order), ["Waiting for Purchase Manager"])
		order = self.act(order, "Take Back", CLERK)
		self.assertEqual(self.waiting(order), [])
		order = self.act(order, "Send for Approval", CLERK)
		order = self.act(order, "Approve", MANAGER)
		self.assertEqual(self.waiting(order), ["Waiting for _Test Director"])
		order = self.act(order, "Approve", DIRECTOR)
		self.assertEqual(self.waiting(order), [])

	def test_second_step_only_above_its_amount(self):
		self.make_rule(steps=(("_Test Director", 10000), ("Purchase Manager", 1000)))
		order = self.act(self.order(10000), "Send for Approval", CLERK)
		self.assertEqual(self.act(order, "Approve", MANAGER).docstatus, 1)

		order = self.act(self.order(10001), "Send for Approval", CLERK)
		order = self.act(order, "Approve", MANAGER)
		self.assertEqual((order.docstatus, order.workflow_state), (0, "Waiting for _Test Director"))
		self.assertRaises(frappe.ValidationError, self.submit, order, MANAGER)
		self.assertEqual(self.act(order, "Approve", DIRECTOR).docstatus, 1)

	def test_own_documents(self):
		rule = self.make_rule()
		order = self.act(self.order(2000, user=MANAGER), "Send for Approval", MANAGER)
		self.assertRaises(frappe.ValidationError, self.act, order, "Approve", MANAGER)
		self.assertRaises(frappe.ValidationError, self.submit, order, MANAGER)

		rule.allow_self_approval = 1
		rule.save()
		self.assertEqual(self.act(order, "Approve", MANAGER).docstatus, 1)
		# an approver has nobody to ask
		self.submit(self.order(2000, user=MANAGER), MANAGER)

	def test_state_cannot_be_made_up(self):
		self.make_rule()
		order = self.order(500)
		with self.set_user(CLERK):
			# too small for a rule when the framework looks, and too large once the totals are known
			doc = frappe.get_doc("Purchase Order", order.name)
			doc.items[0].rate = 5000
			doc.workflow_state = "Waiting for Purchase Manager"
			doc.save()
		self.assertEqual(doc.workflow_state, "Draft")
		self.assertRaises(frappe.ValidationError, self.submit, doc, CLERK)

		with self.set_user(CLERK):
			doc = frappe.get_doc("Purchase Order", order.name)
			doc.base_grand_total = 1
			doc.workflow_state = "Approved"
			self.assertRaises(frappe.ValidationError, doc.submit)

	def test_a_document_that_shrinks_needs_no_approval(self):
		self.make_rule()
		order = self.act(self.order(2000), "Send for Approval", CLERK)
		with self.set_user(MANAGER):
			doc = frappe.get_doc("Purchase Order", order.name)
			doc.items[0].rate = 10
			doc.save()
		self.assertFalse(doc.workflow_state)
		self.assertEqual(self.waiting(doc), [])
		self.submit(doc, CLERK)

	def test_other_companies_are_not_affected(self):
		self.make_rule()
		doc = frappe._dict(doctype="Purchase Order", company=OTHER, base_grand_total=5000)
		self.assertIsNone(approvals.get_rule(doc))
		doc.company = COMPANY
		self.assertIsNotNone(approvals.get_rule(doc))

	def test_only_payments_that_leave(self):
		approvals.create_ready_made_rules(COMPANY)
		rule = frappe.get_doc("Approval Rule", {"company": COMPANY, "document_type": "Payment Entry"})
		rule.enabled = 1
		rule.steps[0].above_amount = 100
		rule.save()

		def payment(payment_type, **args):
			with self.set_user(CLERK):
				entry = create_payment_entry(payment_type=payment_type, paid_amount=500, **args)
				entry.insert()
			return entry

		receipt = payment(
			"Receive",
			party_type="Customer",
			party="_Test Customer",
			paid_from="Debtors - _TC",
			paid_to="_Test Cash - _TC",
		)
		self.submit(receipt, CLERK)
		paid = payment("Pay", paid_from="_Test Cash - _TC", paid_to="Creditors - _TC")
		self.assertRaisesRegex(frappe.ValidationError, "needs approval by", self.submit, paid, CLERK)
		paid = self.act(paid, "Send for Approval", CLERK)
		self.assertEqual(self.act(paid, "Approve", MANAGER).docstatus, 1)

	def test_entries_the_system_makes_go_through(self):
		self.make_rule("Journal Entry", steps=(("Accounts Manager", 0),))
		from erpnext.accounts.doctype.journal_entry.test_journal_entry import make_journal_entry

		with self.set_user(CLERK):
			entry = make_journal_entry("_Test Bank - _TC", "_Test Cash - _TC", 100, save=False)
			entry.posting_date = today()
			entry.insert()
			self.assertRaises(frappe.ValidationError, entry.submit)
			entry = frappe.get_doc("Journal Entry", entry.name)
			entry.flags.ignore_permissions = True
			entry.submit()
		self.assertEqual(entry.docstatus, 1)

	def test_quick_journal_stops_at_the_draft(self):
		from erpnext.accounts.doctype.journal_posting_tool.journal_posting_tool import create_quick_journal

		self.make_rule("Journal Entry", steps=(("Accounts Manager", 50),))
		for amount, posted in ((50, True), (51, False)):
			with self.subTest(amount=amount), self.set_user(CLERK):
				rows = [
					{"account": "_Test Bank - _TC", "debit": amount},
					{"account": "_Test Cash - _TC", "credit": amount},
				]
				result = create_quick_journal(COMPANY, today(), rows, reference_no="1", submit=True)
				self.assertEqual(result["posted"], posted)

	def test_an_approved_order_cannot_grow_past_its_approval(self):
		from erpnext.accounts.services.child_item_update import update_child_qty_rate

		self.make_rule()
		order = self.order(500)
		self.submit(order, CLERK)

		def change(rate, user):
			row = frappe.get_doc("Purchase Order", order.name).items[0]
			items = [{"docname": row.name, "item_code": row.item_code, "rate": rate, "qty": 1}]
			with self.set_user(user):
				update_child_qty_rate("Purchase Order", frappe.as_json(items), order.name)

		change(800, CLERK)
		frappe.db.savepoint("grow")
		self.assertRaisesRegex(frappe.ValidationError, "needs approval by", change, 5000, CLERK)
		frappe.db.rollback(save_point="grow")
		change(5000, MANAGER)
		self.assertEqual(frappe.db.get_value("Purchase Order", order.name, "base_grand_total"), 5000)

	def test_changing_the_rule_returns_what_was_waiting(self):
		rule = self.make_rule()
		order = self.act(self.order(2000), "Send for Approval", CLERK)

		# who approves has not changed
		rule.send_email = 1
		rule.save()
		self.assertEqual(self.state(order), "Waiting for Purchase Manager")

		rule.steps[0].role = "_Test Director"
		rule.save()
		self.assertEqual((self.state(order), self.waiting(order)), ("Draft", []))
		order = self.act(order, "Send for Approval", CLERK)
		self.assertEqual(self.state(order), "Waiting for _Test Director")

		rule.enabled = 0
		rule.save()
		self.assertEqual((self.state(order), self.waiting(order)), ("Draft", []))
		self.submit(order, CLERK)

	def state(self, doc):
		return frappe.db.get_value(doc.doctype, doc.name, approvals.STATE_FIELD)

	def test_deleting_the_rule_removes_the_workflow(self):
		rule = self.make_rule()
		order = self.act(self.order(2000), "Send for Approval", CLERK)
		rule.delete()
		self.assertFalse(frappe.db.exists("Workflow", rule.name))
		self.submit(order, CLERK)

	def test_people_are_told(self):
		self.make_rule()
		frappe.db.delete("Notification Log")
		order = self.act(self.order(2000), "Send for Approval", CLERK)
		people = frappe.get_all("Notification Log", {"document_name": order.name}, pluck="for_user")
		self.assertIn(MANAGER, people)
		self.assertNotIn(CLERK, people)
		self.act(order, "Approve", MANAGER)
		subjects = frappe.get_all(
			"Notification Log", {"document_name": order.name, "for_user": CLERK}, pluck="subject"
		)
		self.assertEqual(len(subjects), 1)
		self.assertIn("was approved", subjects[0])

	def test_what_is_refused(self):
		for message, values in {
			"listed twice": {"steps": (("Purchase Manager", 1), ("Purchase Manager", 2))},
			"may not submit": {"steps": (("Sales User", 1),)},
			"Choose the Amount": {"amount_field": None},
			"in the company's currency": {"amount_field": "grand_total"},
			"for one company already": {
				"conditions": [{"field": "company", "condition": "=", "value": OTHER}]
			},
			"has no field": {"conditions": [{"field": "nothing", "condition": "=", "value": 1}]},
		}.items():
			with self.subTest(message=message):
				self.assertRaisesRegex(frappe.ValidationError, message, self.make_rule, **values)
		for document_type in ("Leave Application", "Expense Claim", "GL Entry", "Item", "POS Invoice"):
			with self.subTest(document_type=document_type):
				self.assertRaisesRegex(
					frappe.ValidationError, "not available", self.make_rule, document_type, amount_field=None
				)

	def test_a_workflow_of_the_user_is_left_alone(self):
		frappe.get_doc(
			{
				"doctype": "Workflow",
				"workflow_name": "_Test Own Workflow",
				"document_type": "Purchase Order",
				"is_active": 1,
				"workflow_state_field": "workflow_state",
				"states": [{"state": "Approved", "doc_status": "0", "allow_edit": "Purchase User"}],
				"transitions": [
					{
						"state": "Approved",
						"action": "Approve",
						"next_state": "Approved",
						"allowed": "Purchase User",
					}
				],
			}
		).insert()
		self.assertRaisesRegex(frappe.ValidationError, "already follows the workflow", self.make_rule)

	def test_document_list_offers_what_a_rule_can_cover(self):
		names = {row[0] for row in approvals.document_type_query("DocType", "", "name", 0, 500, {})}
		self.assertLessEqual({row["document_type"] for row in approvals.READY_MADE}, names)
		self.assertFalse({"Leave Application", "Expense Claim", "GL Entry", "POS Invoice"} & names)

	def test_a_renamed_company_keeps_its_approvals(self):
		rule = self.make_rule()
		rule.db_set("company", OTHER)
		approvals.after_rename_company(None, None, COMPANY, OTHER)
		values = frappe.get_all(
			"Workflow Condition", {"parent": rule.name, "field": "company"}, pluck="value"
		)
		self.assertEqual(values, [OTHER])
