"""Approval of documents before they are submitted.

An Approval Rule says who approves which documents of one company, and above what amount. Each rule that has
been switched on is carried out by a workflow of the framework, which this module writes. The conditions of
the workflow pick the documents, so a document that needs no approval is submitted as if there were no
workflow.

The workflow alone decides what the form shows. Somebody who submits in another way, such as from the list or
over the API, would get past it, so `check_submit` asks again on the server, with the final amounts.
"""

import frappe
from frappe import N_, _
from frappe.model.workflow import get_transitions, get_workflow_name, get_workflow_names, has_approval_access
from frappe.utils import flt, fmt_money, get_link_to_form

STATE_FIELD = "workflow_state"
DRAFT, APPROVED, REJECTED = N_("Draft"), N_("Approved"), N_("Rejected")
SEND, APPROVE, REJECT, TAKE_BACK = (
	N_("Send for Approval"),
	N_("Approve"),
	N_("Reject"),
	N_("Take Back"),
)
SUBMIT = N_("Submit")
EVERYONE = "Desk User"
# held by every session, also by a customer who orders online
ANYONE = "Guest"

STYLES = {DRAFT: "", APPROVED: "Success", REJECTED: "Danger"}

# Created for every company, switched off. The amounts are the user's to fill in.
READY_MADE = (
	{
		"document_type": "Payment Entry",
		"amount_field": "base_paid_amount",
		"role": "Accounts Manager",
		"conditions": (("payment_type", "=", "Pay"),),
	},
	{
		"document_type": "Journal Entry",
		"amount_field": "total_debit",
		"role": "Accounts Manager",
		# entries the system makes itself
		"conditions": (("is_system_generated", "=", "0"), ("voucher_type", "!=", "Depreciation Entry")),
	},
	{"document_type": "Purchase Order", "amount_field": "base_grand_total", "role": "Purchase Manager"},
	{"document_type": "Purchase Invoice", "amount_field": "base_grand_total", "role": "Accounts Manager"},
	{"document_type": "Material Request", "amount_field": None, "role": "Purchase Manager"},
	{"document_type": "Sales Order", "amount_field": "base_grand_total", "role": "Sales Manager"},
)

# the fields that say how much a document is worth, best first
AMOUNT_FIELDS = ("base_grand_total", "base_paid_amount", "total_debit")

# HR requests go to the approver of the employee, and a till cannot wait for an approval
APPROVER_FIELDS = ("expense_approver", "leave_approver", "approver")
NOT_OFFERED = ("POS Invoice", "POS Invoice Merge Log", "POS Opening Entry", "POS Closing Entry")


def get_pending_state(role: str) -> str:
	return f"Waiting for {role}"


def create_ready_made_rules(company: str):
	for template in READY_MADE:
		if frappe.db.exists(
			"Approval Rule", {"company": company, "document_type": template["document_type"]}
		):
			continue
		frappe.get_doc(
			{
				"doctype": "Approval Rule",
				"enabled": 0,
				"company": company,
				"document_type": template["document_type"],
				"amount_field": template["amount_field"],
				"steps": [{"role": template["role"], "above_amount": 0}],
				"conditions": [
					{"field": field, "condition": condition, "value": value}
					for field, condition, value in template.get("conditions", ())
				],
			}
		).insert(ignore_permissions=True)


# ---- the workflow of a rule ----


def write_workflow(rule):
	"""Create or update the workflow that carries out the rule. It has the name of the rule."""
	exists = frappe.db.exists("Workflow", rule.name)
	if not exists and not rule.enabled:
		return

	workflow = frappe.get_doc("Workflow", rule.name) if exists else frappe.new_doc("Workflow")
	if not rule.enabled:
		if workflow.is_active:
			workflow.is_active = 0
			save_workflow(workflow)
		return

	for state in get_states(rule):
		if not frappe.db.exists("Workflow State", state["state"]):
			style = STYLES.get(state["state"], "Warning")
			frappe.get_doc(
				{"doctype": "Workflow State", "workflow_state_name": state["state"], "style": style}
			).insert(ignore_permissions=True)
	for action in (SEND, APPROVE, REJECT, TAKE_BACK, SUBMIT):
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)

	workflow.update(
		{
			"workflow_name": rule.name,
			"document_type": rule.document_type,
			"is_active": 1,
			"workflow_state_field": STATE_FIELD,
			"send_email_alert": rule.send_email,
			"conditions": get_conditions(rule),
			"states": get_states(rule),
			"transitions": get_transition_rows(rule),
			"workflow_data": None,
		}
	)
	save_workflow(workflow)


def save_workflow(workflow):
	workflow.flags.ignore_permissions = True
	# the framework announces the hidden field it adds for the state
	muted, frappe.flags.mute_messages = frappe.flags.mute_messages, True
	try:
		workflow.save()
	finally:
		frappe.flags.mute_messages = muted


def get_conditions(rule) -> list[dict]:
	rows = [{"field": "company", "condition": "=", "value": rule.company}]
	rows += [{"field": d.field, "condition": d.condition, "value": d.value} for d in rule.conditions]
	if above := flt(rule.steps[0].above_amount):
		rows.append({"field": rule.amount_field, "condition": ">", "value": write_amount(above)})
	return rows


def write_amount(amount) -> str:
	return f"{flt(amount):.9f}".rstrip("0").rstrip(".")


def get_states(rule) -> list[dict]:
	# Only documents that wait should appear in the lists of the approvers, so the states nobody waits in
	# are optional. The first step is optional for the same reason: a draft is not waiting to be sent.
	rows = [
		{"state": DRAFT, "allow_edit": EVERYONE, "is_optional_state": 1, "avoid_status_override": 1},
	]
	for i, step in enumerate(rule.steps):
		rows.append(
			{
				"state": get_pending_state(step.role),
				"allow_edit": step.role,
				"is_optional_state": int(i == 0),
				"send_email": rule.send_email,
			}
		)
	rows.append({"state": APPROVED, "doc_status": "1", "allow_edit": EVERYONE, "avoid_status_override": 1})
	rows.append({"state": REJECTED, "allow_edit": EVERYONE})
	return [{"doc_status": "0", **row} for row in rows]


def get_transition_rows(rule) -> list[dict]:
	first = get_pending_state(rule.steps[0].role)
	rows = [
		{"state": state, "action": SEND, "next_state": first, "allowed": EVERYONE, "allow_self_approval": 1}
		for state in (DRAFT, REJECTED)
	]
	for i, step in enumerate(rule.steps):
		state = get_pending_state(step.role)
		approve = {
			"state": state,
			"action": APPROVE,
			"allowed": step.role,
			"allow_self_approval": rule.allow_self_approval,
		}
		following = rule.steps[i + 1] if i + 1 < len(rule.steps) else None
		if not following:
			rows.append({**approve, "next_state": APPROVED})
		else:
			waiting = get_pending_state(following.role)
			if above := flt(following.above_amount):
				amount = f"(doc.{rule.amount_field} or 0)"
				limit = write_amount(above)
				rows.append({**approve, "next_state": waiting, "condition": f"{amount} > {limit}"})
				rows.append({**approve, "next_state": APPROVED, "condition": f"{amount} <= {limit}"})
			else:
				rows.append({**approve, "next_state": waiting})
		rows.append(
			{
				"state": state,
				"action": REJECT,
				"next_state": REJECTED,
				"allowed": step.role,
				"allow_self_approval": 1,
			}
		)
		rows.append(
			{
				"state": state,
				"action": TAKE_BACK,
				"next_state": DRAFT,
				"allowed": EVERYONE,
				"allow_self_approval": 1,
				"condition": "doc.owner == frappe.session.user",
			}
		)
	# Entries of the system and of approvers are submitted without being sent for approval, which newer
	# versions of the framework refuse unless a transition allows it. `check_submit` decides who may. The
	# condition holds only while a document is being submitted, so the action is never offered on a form.
	rows += [
		{
			"state": state["state"],
			"action": SUBMIT,
			"next_state": APPROVED,
			"allowed": ANYONE,
			"allow_self_approval": 1,
			"condition": "doc.docstatus == 1",
		}
		for state in get_states(rule)
		if state["doc_status"] == "0"
	]
	return rows


def return_waiting_documents(rule) -> int:
	"""Send the drafts that were sent for approval back to the start, because the rule they wait under has
	changed. Returns how many there were."""
	if not frappe.db.has_column(rule.document_type, STATE_FIELD):
		return 0

	names = frappe.get_all(
		rule.document_type,
		filters={"company": rule.company, "docstatus": 0, STATE_FIELD: ("not in", ("", DRAFT))},
		pluck="name",
	)
	for name in names:
		frappe.db.set_value(rule.document_type, name, STATE_FIELD, DRAFT, update_modified=False)
		close_actions(rule.document_type, name)
	return len(names)


def close_actions(doctype: str, name: str, state: str | None = None):
	"""Take a document off the lists of those who are no longer asked to approve it."""
	filters = {"reference_doctype": doctype, "reference_name": name, "status": "Open"}
	if state:
		filters["workflow_state"] = ("!=", state)
	for action in frappe.get_all("Workflow Action", filters=filters, pluck="name"):
		frappe.db.set_value("Workflow Action", action, "status", "Completed")


# ---- the documents ----


def get_rule(doc):
	"""The rule that is on and applies to this document."""
	if not is_covered(doc.doctype):
		return None
	workflow = get_workflow_name(doc.doctype, doc)
	return frappe.get_cached_doc("Approval Rule", workflow) if is_rule(workflow) else None


def is_covered(doctype: str) -> bool:
	"""Whether any rule is on for these documents. Runs on every save, and is answered from the cache."""
	if frappe.flags.in_install or frappe.flags.in_migrate:
		return False
	return any(is_rule(name) for name in get_workflow_names(doctype))


def is_rule(workflow: str | None) -> bool:
	return bool(workflow) and bool(frappe.db.exists("Approval Rule", workflow, cache=True))


def get_needed_steps(rule, doc) -> list[str]:
	"""The roles that have to approve this document, in order."""
	amount = flt(doc.get(rule.amount_field)) if rule.amount_field else 0
	return [step.role for step in rule.steps if not flt(step.above_amount) or amount > flt(step.above_amount)]


def check_state(doc, method=None):
	"""`validate` of every document. The framework looked at the state before the totals were calculated, so
	a document may only now turn out to need approval, or not to need it any more."""
	if doc.docstatus != 0 or not is_covered(doc.doctype):
		return

	state = doc.get(STATE_FIELD)
	if not get_rule(doc):
		if state and not get_workflow_name(doc.doctype, doc):
			doc.set(STATE_FIELD, None)
		return

	before = doc.get_doc_before_save()
	old = before.get(STATE_FIELD) if before else None
	if not state:
		doc.set(STATE_FIELD, old or DRAFT)
	elif state not in (old, DRAFT):
		user = frappe.session.user
		if (
			not old
			or not get_workflow_name(doc.doctype, before)
			or not any(
				row.next_state == state and has_approval_access(user, before, row)
				for row in get_transitions(before)
			)
		):
			doc.set(STATE_FIELD, old or DRAFT)


def check_submit(doc, method=None):
	"""`before_submit` of every document."""
	rule = get_rule(doc)
	if not rule or is_posted_by_system(doc):
		return

	steps = get_needed_steps(rule, doc)
	before = doc.get_doc_before_save()
	states = [get_pending_state(role) for role in steps]
	state = before.get(STATE_FIELD) if before else None
	remaining = steps[states.index(state) :] if state in states else steps
	if may_approve(rule, doc, remaining):
		return

	frappe.throw(
		_("{0} needs approval by {1}. Save it as a draft, then choose Actions > {2}.").format(
			describe(rule, doc), _(" and then ").join(frappe.bold(_(role)) for role in remaining), _(SEND)
		),
		title=_("Approval Needed"),
	)


def check_change_after_submit(doc, method=None):
	"""`before_update_after_submit` of every document. An approved order can be made larger, and may then
	need somebody who has not seen it."""
	rule = get_rule(doc)
	before = doc.get_doc_before_save()
	if not rule or not before or is_posted_by_system(doc):
		return

	had = get_needed_steps(rule, before) if get_workflow_name(doc.doctype, before) == rule.name else []
	added = [role for role in get_needed_steps(rule, doc) if role not in had]
	if added and not may_approve(rule, doc, added):
		frappe.throw(
			_("With this change, {0} needs approval by {1}. Ask them to make the change.").format(
				describe(rule, doc), _(" and then ").join(frappe.bold(_(role)) for role in added)
			),
			title=_("Approval Needed"),
		)


def may_approve(rule, doc, roles: list[str]) -> bool:
	user = frappe.session.user
	return set(roles) <= set(frappe.get_roles(user)) and has_approval_access(
		user, doc, {"allow_self_approval": rule.allow_self_approval}
	)


def is_posted_by_system(doc) -> bool:
	"""Entries that follow from something else, such as the journal of a payroll or of a scheduled job. They
	are saved without asking for the user's permissions, which no request from outside can do."""
	return bool(
		doc.flags.ignore_permissions
		or doc.get("is_system_generated")
		or (frappe.session.user == "Administrator" and not getattr(frappe.local, "request", None))
	)


def describe(rule, doc) -> str:
	text = _(doc.doctype) if doc.is_new() else f"{_(doc.doctype)} {frappe.bold(doc.name)}"
	if rule.amount_field:
		amount = fmt_money(doc.get(rule.amount_field), currency=rule.currency)
		text = _("{0} of {1}").format(text, amount)
	return text


def after_save(doc, method=None):
	"""`on_update` of every document: tell people when it is their turn, or that it was decided."""
	if not is_covered(doc.doctype):
		return

	before = doc.get_doc_before_save()
	old, state = before.get(STATE_FIELD) if before else None, doc.get(STATE_FIELD)
	if old == state:
		return
	if old:
		close_actions(doc.doctype, doc.name, state)

	rule = get_rule(doc)
	if not rule or is_posted_by_system(doc):
		return

	user = frappe.session.user
	link_text = describe(rule, doc)
	if role := next((step.role for step in rule.steps if get_pending_state(step.role) == state), None):
		subject = _("{0} is waiting for your approval").format(link_text)
		people = [
			name
			for name in get_users_with_role(role)
			if name != user and doc.has_permission("read", user=name)
		]
	elif old and state in (APPROVED, REJECTED) and doc.owner != user:
		subject = _("{0} was approved") if state == APPROVED else _("{0} was rejected")
		subject = subject.format(link_text)
		people = [doc.owner]
	else:
		return
	notify(people, subject, doc)


def get_users_with_role(role: str) -> list[str]:
	from frappe.utils.user import get_users_with_role

	return [user for user in get_users_with_role(role) if user not in ("Administrator", "Guest")]


def notify(people: list[str], subject: str, doc):
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	if people:
		enqueue_create_notification(
			people,
			{
				"type": "Alert",
				"document_type": doc.doctype,
				"document_name": doc.name,
				"subject": subject,
				"from_user": frappe.session.user,
			},
		)


def needs_approval(doc) -> bool:
	"""For code that saves and submits in one go: whether to stop at the draft."""
	rule = get_rule(doc)
	return bool(rule) and not may_approve(rule, doc, get_needed_steps(rule, doc))


# ---- the companies ----


def after_insert_company(doc, method=None):
	create_ready_made_rules(doc.name)


def on_trash_company(doc, method=None):
	for rule in frappe.get_all("Approval Rule", filters={"company": doc.name}, pluck="name"):
		frappe.delete_doc("Approval Rule", rule, ignore_permissions=True, force=True)


def after_rename_company(doc, method, old_name: str, new_name: str, merge: bool = False):
	"""The conditions of a workflow hold the name of the company as text."""
	rules = frappe.get_all(
		"Approval Rule",
		filters={"company": new_name},
		fields=["name", "document_type", "enabled"],
		order_by="enabled desc, creation",
	)
	seen = set()
	for row in rules:
		# two companies that became one have two rules for the same documents
		if row.document_type in seen:
			frappe.delete_doc("Approval Rule", row.name, ignore_permissions=True, force=True)
			continue
		seen.add(row.document_type)
	for row in rules:
		if row.enabled and frappe.db.exists("Approval Rule", row.name):
			write_workflow(frappe.get_doc("Approval Rule", row.name))


# ---- the form of a rule ----


@frappe.whitelist()
def get_document_options(document_type: str) -> dict:
	"""The amounts, the fields for conditions, and the approvers that make sense for these documents."""
	frappe.has_permission("Approval Rule", "read", throw=True)
	meta = frappe.get_meta(document_type)
	return {
		"amount_fields": [
			{"value": df.fieldname, "label": _(df.label, context=document_type)}
			for df in get_amount_fields(meta)
		],
		"default_amount_field": get_default_amount_field(meta),
		"fields": [
			{"value": df.fieldname, "label": f"{_(df.label, context=document_type)} ({df.fieldname})"}
			for df in meta.fields
			if df.label
			and df.fieldtype in ("Select", "Link", "Check", "Data", "Int", "Float", "Currency", "Date")
		],
		"roles": get_approver_roles(meta),
	}


def get_amount_fields(meta) -> list:
	"""Only amounts in the currency of the company can be compared with a limit."""
	return [
		df
		for df in meta.fields
		if df.fieldtype == "Currency"
		and (df.options or "").lower() == "company:company:default_currency"
		and not df.is_virtual
	]


def get_default_amount_field(meta) -> str | None:
	fields = {df.fieldname for df in get_amount_fields(meta)}
	return next((name for name in AMOUNT_FIELDS if name in fields), None)


def get_approver_roles(meta) -> list[str]:
	"""The last approval submits the document, so an approver has to be allowed to."""
	return sorted({row.role for row in meta.permissions if row.submit and row.write and not row.permlevel})


def can_have_rule(meta) -> bool:
	company = meta.get_field("company")
	return bool(
		meta.is_submittable
		and not meta.in_create
		and company
		and company.options == "Company"
		and meta.name not in NOT_OFFERED
		and not any(meta.has_field(field) for field in APPROVER_FIELDS)
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def document_type_query(doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict):
	frappe.has_permission("Approval Rule", "read", throw=True)
	names = frappe.get_all(
		"DocType",
		filters=[
			["DocType", "is_submittable", "=", 1],
			["DocType", "istable", "=", 0],
			["DocType", "in_create", "=", 0],
			["DocField", "fieldname", "=", "company"],
			["DocType", "name", "like", f"%{txt}%"],
		],
		pluck="name",
		distinct=True,
	)
	return [(name,) for name in sorted(names) if can_have_rule(frappe.get_meta(name))][
		start : start + page_len
	]
