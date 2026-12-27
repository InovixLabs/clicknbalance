"""Stops two people from changing the same invoice, order or credit balance at the same moment."""

import frappe
from frappe import _


class VoucherChangedError(frappe.QueryDeadlockError, frappe.ValidationError):
	"""Someone else changed the voucher meanwhile. Background jobs try again, as they do on a deadlock, and
	people get the message."""

	http_status_code = 417


def lock_unchanged(doctype: str, names, fields: list[str], message: str | None = None):
	"""Hold the records until this transaction ends, so that others who need them wait.

	The one that waited still sees the records as they were when it began, without the other's change. It
	would go on with old amounts, so it is stopped."""
	filters = {"name": ("in", sorted(set(names)))}
	is_row = frappe.get_meta(doctype).istable
	fields = ["name", *(["parenttype", "parent"] if is_row else []), *fields]
	seen = frappe.db.get_values(doctype, filters, fields, as_dict=True, order_by="name")
	latest = frappe.db.get_values(doctype, filters, fields, as_dict=True, order_by="name", for_update=True)
	if seen == latest:
		return

	changed = next((row for row in seen if row not in latest), None) or latest[0]
	frappe.throw(
		message
		or _(
			"{0} {1} was changed by someone else while you were saving. Refresh the page, check the amounts and try again."
		).format(
			_(changed.parenttype if is_row else doctype),
			frappe.bold(changed.parent if is_row else changed.name),
		),
		title=_("Please Try Again"),
		exc=VoucherChangedError,
	)
