# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, get_link_to_form

from erpnext.setup import approvals


class ApprovalRule(Document):
	"""Who approves which documents of a company. `erpnext.setup.approvals` carries it out."""

	def validate(self):
		self.validate_document()
		self.validate_duplicate()
		self.validate_steps()
		if self.enabled:
			self.validate_conditions()
			self.validate_approvers()
			self.validate_other_workflows()

	def validate_document(self):
		meta = frappe.get_meta(self.document_type)
		if not approvals.can_have_rule(meta):
			frappe.throw(
				_("Approval rules are not available for {0}.").format(frappe.bold(_(self.document_type)))
			)
		if self.amount_field and self.amount_field not in {
			df.fieldname for df in approvals.get_amount_fields(meta)
		}:
			frappe.throw(_("Choose an amount in the company's currency."))

	def validate_duplicate(self):
		other = frappe.db.exists(
			"Approval Rule",
			{"company": self.company, "document_type": self.document_type, "name": ("!=", self.name)},
		)
		if other:
			frappe.throw(
				_("{0} already has a rule for {1}: {2}. Add the steps there.").format(
					self.company, _(self.document_type), get_link_to_form("Approval Rule", other)
				)
			)

	def validate_steps(self):
		self.steps.sort(key=lambda step: flt(step.above_amount))
		roles = set()
		for idx, step in enumerate(self.steps, 1):
			step.idx = idx
			if step.role in roles:
				frappe.throw(_("{0} is listed twice. Give each step its own role.").format(_(step.role)))
			roles.add(step.role)
			if flt(step.above_amount) and not self.amount_field:
				frappe.throw(_("Choose the Amount to Compare, or set the amounts of the steps to 0."))

	def validate_conditions(self):
		meta = frappe.get_meta(self.document_type)
		for row in self.conditions:
			if not meta.has_field(row.field):
				frappe.throw(_("{0} has no field {1}.").format(_(self.document_type), row.field))
			if row.field == "company":
				frappe.throw(_("The rule is for one company already. Remove the condition on Company."))

	def validate_approvers(self):
		allowed = approvals.get_approver_roles(frappe.get_meta(self.document_type))
		for step in self.steps:
			if step.role not in allowed:
				frappe.throw(
					_(
						"{0} may not submit {1}, so they cannot approve it. Choose another role, or allow it in Role Permissions. These roles can: {2}"
					).format(frappe.bold(_(step.role)), _(self.document_type), ", ".join(map(_, allowed)))
				)

	def validate_other_workflows(self):
		for name in frappe.get_all(
			"Workflow", {"document_type": self.document_type, "is_active": 1}, pluck="name"
		):
			if not frappe.db.exists("Approval Rule", name):
				frappe.throw(
					_("{0} already follows the workflow {1}. Switch that off first.").format(
						_(self.document_type), get_link_to_form("Workflow", name)
					)
				)

	def on_update(self):
		before = self.get_doc_before_save()
		if before and before.enabled and self.is_changed_since(before):
			if returned := approvals.return_waiting_documents(self):
				frappe.msgprint(
					_("{0} documents that were waiting for approval are drafts again.").format(returned)
				)
		approvals.write_workflow(self)
		if self.enabled or (before and before.enabled):
			frappe.clear_cache(doctype=self.document_type)

	def is_changed_since(self, before) -> bool:
		def values(doc):
			return [
				[(row.get("role"), flt(row.get("above_amount"))) for row in doc.steps],
				[(row.field, row.condition, row.value) for row in doc.conditions],
				doc.amount_field or None,
				doc.enabled,
			]

		return values(self) != values(before)

	def on_trash(self):
		if self.enabled:
			approvals.return_waiting_documents(self)

	def after_delete(self):
		if frappe.db.exists("Workflow", self.name):
			frappe.delete_doc("Workflow", self.name, ignore_permissions=True, force=True)
