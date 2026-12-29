# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

"""Keeps the companies of one site apart.

Three kinds of people use a site:

- The administrator (Administrator, or a System Manager without a company) sees every company.
- A company owner (role Company Owner) and their staff are limited to their companies.

What limits someone is a User Permission on Company, which the framework applies to every record with a Company. This
module covers what that leaves open:

- Records without a company belong to the company of the person who made them. Those of the administrator are shared:
  everybody can use them, only the administrator can change them.
- Customers, suppliers and items are given the company of the person who makes them (`restrict_to_companies`).
- Settings that hold for the whole site can only be changed by the administrator.
- People see and share with people of their own company only.
- A System Manager could lift the limit, so nobody can be both.

`keep_companies_apart` in Global Defaults goes further, for companies that have nothing to do with each other: what the
administrator makes gets a company too, and nobody but the administrator can sign in without one. When the second
company is added, the first one gets everything that was there. Without it the site suits companies of one group.
"""

import json

import frappe
from frappe import _
from frappe.query_builder.functions import IfNull
from frappe.utils import cint, escape_html
from frappe.utils.caching import request_cache
from pypika.terms import Criterion
from werkzeug.exceptions import HTTPException
from werkzeug.utils import redirect
from werkzeug.wrappers import Response

from erpnext.setup.branding import ICON, PRODUCT, SUPPORT_EMAIL

OWNER_ROLE = "Company Owner"
OWNER_PROFILE = "Company Owner"
ADMIN_ROLE = "System Manager"

# roles that reach beyond one company, so nobody who is limited to a company gets them
SITE_ROLES = frozenset(
	{
		"Administrator",
		ADMIN_ROLE,
		"Script Manager",
		"Studio User",
		"Workspace Manager",
		"Website Manager",
		"Report Manager",
		"Dashboard Manager",
		"Platform Owner",
		"Translator",
		"Knowledge Base Editor",
		"Newsletter Manager",
	}
)

MASTERS = ("Customer", "Supplier", "Item")

# they follow the records they belong to, and the framework checks those
NOT_SHARED = frozenset(
	{
		"Comment",
		"Contact",
		"Address",
		"Communication",
		"DocShare",
		"Event",
		"File",
		"Kanban Board",
		"List Filter",
		"Note",
		"Notification Log",
		"Notification Settings",
		"Prepared Report",
		"Reminder",
		"Tag Link",
		"ToDo",
		"Version",
		"Workflow Action",
	}
)
# shown only to the company of the person who made them, even when that is the administrator
PRIVATE = frozenset(
	{"Appointment", "Call Log", "Communication", "Contract", "Email Account", "Email Group", "SMS Log"}
)
# records of the framework that everyone uses
SHARED_FRAMEWORK_RECORDS = frozenset(
	{
		"Address Template",
		"Assignment Rule",
		"Country",
		"Currency",
		"Email Account",
		"Email Template",
		"Gender",
		"Letter Head",
		"Print Format",
		"Print Heading",
		"Report",
		"Salutation",
		"UTM Campaign",
		"UTM Medium",
		"UTM Source",
		"User Group",
	}
)
# single records that act on every company although their name does not say so
SITE_TOOLS = frozenset({"Global Defaults", "BOM Update Tool", "Rename Tool", "SMS Center"})
CHANGES = frozenset({"write", "submit", "cancel", "amend", "delete", "share", "import"})


# who is limited


def get_companies(user: str | None = None) -> tuple[str, ...] | None:
	"""The companies `user` is limited to, or None for someone who sees every company."""
	user = user or frappe.session.user
	if user in ("Administrator", "Guest"):
		return None
	return get_limits().get(user)


def is_limited(user: str | None = None) -> bool:
	return get_companies(user) is not None


def is_administrator(user: str | None = None) -> bool:
	"""Someone who runs the whole site."""
	user = user or frappe.session.user
	return user == "Administrator" or (ADMIN_ROLE in frappe.get_roles(user) and not is_limited(user))


def ensure_administrator() -> None:
	if not is_administrator():
		frappe.throw(_("Only the administrator can do this."), frappe.PermissionError)


@request_cache
def get_limits() -> dict[str, tuple[str, ...]]:
	"""Everyone who is limited, with their companies including the subsidiaries of these."""
	permission = frappe.qb.DocType("User Permission")
	rows = (
		frappe.qb.from_(permission)
		.select(permission.user, permission.for_value, permission.hide_descendants)
		.where(permission.allow == "Company")
		.run()
	)
	if not rows:
		return {}

	company = frappe.qb.DocType("Company")
	tree = {
		name: (lft, rgt)
		for name, lft, rgt in frappe.qb.from_(company).select(company.name, company.lft, company.rgt).run()
	}
	limits: dict[str, set[str]] = {}
	for user, name, only_itself in rows:
		mine = limits.setdefault(user, set())
		if name not in tree:
			continue
		mine.add(name)
		if not only_itself:
			lft, rgt = tree[name]
			mine.update(other for other, (left, right) in tree.items() if lft < left and right < rgt)
	return {user: tuple(sorted(companies)) for user, companies in limits.items()}


@request_cache
def get_colleagues(user: str) -> frozenset[str]:
	"""People limited to at least one of the companies of `user`, with `user`."""
	mine = set(get_companies(user) or ())
	return frozenset({user, *(other for other, companies in get_limits().items() if mine & set(companies))})


@request_cache
def get_strangers(user: str) -> frozenset[str]:
	"""People who are limited to other companies than `user`."""
	return frozenset(get_limits()) - get_colleagues(user)


def clear_limits(doc=None, method=None) -> None:
	"""Forget who is limited to what, after a change (`User Permission` and `Company` hooks)."""
	if cache := getattr(frappe.local, "request_cache", None):
		for function in (get_limits, get_colleagues, get_strangers):
			cache.pop(function.__wrapped__, None)


def keep_people_of(users: list[str], company: str | None) -> list[str]:
	"""The ones among `users` who may know about `company`."""
	limits = get_limits()
	return [user for user in users if user not in limits or not company or company in limits[user]]


def filter_role_recipients(users: list[str], doc) -> list[str]:
	"""A Notification for a role tells nobody about another company (`role_recipients` hook)."""
	return [user for user in users if not is_limited(user) or doc.has_permission("read", user=user)]


# records without a company


def get_company_fields(meta) -> list[str]:
	return [df.fieldname for df in meta.get_link_fields() if df.options == "Company"]


def get_links(doctype: str) -> tuple:
	"""The links that tell the company of a record without one."""
	from erpnext.controllers.linked_company_permission import COMPANY_LINKS

	return COMPANY_LINKS.get(doctype, ())


def get_permission_query_conditions(user=None, doctype=None):
	"""Leave out what other companies made (`*` hook)."""
	user = user or frappe.session.user
	if not doctype or not is_limited(user):
		return None

	table = frappe.qb.DocType(doctype)
	if doctype == "User":
		return table.name.isin(sorted(get_colleagues(user)))
	if doctype == "Company":
		return table.name.isin(get_companies(user) or [""])

	meta = frappe.get_meta(doctype)
	if meta.issingle or meta.istable or meta.get("is_virtual"):
		return None

	if doctype in PRIVATE:
		visible = table.owner.isin(sorted(get_colleagues(user)))
	else:
		# someone who was deleted belonged to a company nobody can tell any more
		person = frappe.qb.DocType("User")
		visible = table.owner.isin(
			frappe.qb.from_(person)
			.select(person.name)
			.where(person.name.notin(sorted({"Guest", *get_strangers(user)})))
		)
		if links := get_links(doctype):
			# visitors make some records, such as job applications. The linked record tells whose they are.
			linked = Criterion.any(IfNull(table[link.fieldname], "") != "" for link in links)
			visible = visible | ((table.owner == "Guest") & linked)

	# one with a company is checked by it
	checked = [IfNull(table[field], "") != "" for field in get_company_fields(meta)]
	if doctype in MASTERS:
		checked.append(table.restrict_to_companies == 1)
	conditions = [Criterion.any([*checked, visible])]
	if doctype in ("Contact", "Address"):
		if blocked := get_parties_of_others(user, doctype):
			conditions.append(table.name.notin(blocked))
	return Criterion.all(conditions)


def only_visible(doctype: str) -> list:
	"""The same as filters, for a report that lists every territory or leave type with `frappe.get_all`."""
	condition = get_permission_query_conditions(doctype=doctype)
	return [] if condition is None else [condition]


def get_parties_of_others(user: str, doctype: str):
	"""Contacts and addresses of customers and suppliers that belong to other companies only."""
	from erpnext.stock.doctype.company_restriction.company_restriction import get_restriction_criterion

	link = frappe.qb.DocType("Dynamic Link")
	hidden = []
	for party_type in ("Customer", "Supplier"):
		party = frappe.qb.DocType(party_type)
		others = (
			frappe.qb.from_(party)
			.select(party.name)
			.where(get_restriction_criterion(party_type, get_companies(user) or [""]).negate())
		)
		hidden.append((link.link_doctype == party_type) & link.link_name.isin(others))
	company = frappe.qb.DocType("Company")
	others = (
		frappe.qb.from_(company).select(company.name).where(company.name.notin(get_companies(user) or [""]))
	)
	hidden.append((link.link_doctype == "Company") & link.link_name.isin(others))
	return (
		frappe.qb.from_(link).select(link.parent).where((link.parenttype == doctype) & Criterion.any(hidden))
	)


def has_permission(doc, ptype=None, user=None) -> bool:
	"""The same for one record, and who may change what everybody shares (`*` hook)."""
	user = user or frappe.session.user
	if not is_limited(user):
		return True

	if doc.doctype == "User":
		return doc.name == user or (doc.name in get_colleagues(user) and ptype not in CHANGES)
	if doc.doctype == "Company":
		return doc.name in get_companies(user) and ptype not in ("create", "delete", "import")

	meta = doc.meta
	if meta.issingle:
		return ptype not in CHANGES or not is_site_setting(doc.doctype)
	if doc.is_new() or meta.istable or any(doc.get(field) for field in get_company_fields(meta)):
		return True

	if not doc.get("restrict_to_companies") and not is_visible(doc, user):
		return False
	if doc.doctype in ("Contact", "Address") and is_of_other_company(doc, user):
		return False
	if ptype not in CHANGES or not is_shared(doc, user):
		return True
	# everybody keeps the rows of their own company there, see `keep_shared_record`
	return ptype == "write" and bool(get_company_tables(meta))


def is_visible(doc, user: str) -> bool:
	owner = doc.owner
	if owner in get_colleagues(user):
		return True
	if doc.doctype in PRIVATE and doc.doctype != "Communication":
		return False
	if owner == "Guest":
		return doc.doctype in NOT_SHARED or any(doc.get(link.fieldname) for link in get_links(doc.doctype))
	return owner not in get_strangers(user) and bool(frappe.db.exists("User", owner, cache=True))


def is_site_setting(doctype: str) -> bool:
	return doctype.endswith("Settings") or doctype in SITE_TOOLS


def is_shared(doc, user: str) -> bool:
	"""Whether other companies use this record too."""
	if doc.get("restrict_to_companies"):
		return not {row.company for row in doc.get("allowed_companies") or []} <= set(
			get_companies(user) or ()
		)
	if doc.owner in get_colleagues(user) or doc.doctype in NOT_SHARED or get_links(doc.doctype):
		return False
	if any(doc.get(field) for field in get_company_fields(doc.meta)):
		return False
	return doc.doctype in SHARED_FRAMEWORK_RECORDS or is_ours(doc.meta.module)


def is_ours(module: str) -> bool:
	return (frappe.local.module_app or {}).get(frappe.scrub(module or "")) == "erpnext"


def is_of_other_company(doc, user: str) -> bool:
	from erpnext.stock.doctype.company_restriction.company_restriction import get_blocked_masters

	mine = get_companies(user) or ()
	for link in doc.get("links") or []:
		if link.link_doctype == "Company" and link.link_name not in mine:
			return True
		if link.link_doctype in ("Customer", "Supplier") and get_blocked_masters(
			link.link_doctype, [link.link_name], list(mine) or [""]
		):
			return True
	return False


# shared records with a row for each company, such as the bank account of a mode of payment


def get_company_tables(meta) -> dict[str, str]:
	"""Tables with a row for each company, with the field of the company."""
	tables = {}
	for table in meta.get_table_fields():
		if table.options == "Company Restriction":
			continue
		if fields := get_company_fields(frappe.get_meta(table.options)):
			tables[table.fieldname] = fields[0]
	return tables


def get_child_row_condition(user: str, doctype: str, table):
	"""The same in lists (`child_row_conditions` hook)."""
	companies = get_companies(user)
	if companies is None:
		return None
	meta = frappe.get_meta(doctype)
	fields = get_company_fields(meta) if meta.istable else []
	return (
		Criterion.all(IfNull(table[field], "").isin(["", *companies]) for field in fields) if fields else None
	)


class CompanyRows:
	"""Shows people the rows of their own company only (`extend_doctype_class`)."""

	def apply_fieldlevel_read_permissions(self):
		super().apply_fieldlevel_read_permissions()
		companies = get_companies()
		if companies is None:
			return
		tables = get_company_tables(self.meta)
		if self.meta.has_field("allowed_companies"):
			tables["allowed_companies"] = "company"
		for table, field in tables.items():
			rows = self.get(table) or []
			mine = [row for row in rows if not row.get(field) or row.get(field) in companies]
			if len(mine) < len(rows):
				self.set(table, mine)


def keep_shared_record(doc, method=None) -> None:
	"""Someone limited to a company changes nothing but the rows of that company (`before_validate`)."""
	user = frappe.session.user
	if doc.flags.ignore_permissions or not is_limited(user):
		return
	companies = get_companies(user)
	tables = get_company_tables(doc.meta)
	before = None if doc.is_new() else doc.get_doc_before_save()
	if not before:
		for table, field in tables.items():
			doc.set(
				table,
				[row for row in doc.get(table) or [] if not row.get(field) or row.get(field) in companies],
			)
		return
	for table, field in tables.items():
		others = [
			row for row in before.get(table) or [] if row.get(field) and row.get(field) not in companies
		]
		mine = [row for row in doc.get(table) or [] if not row.get(field) or row.get(field) in companies]
		if others:
			doc.set(table, [*others, *mine])
			for idx, row in enumerate(doc.get(table), 1):
				row.idx = idx

	if not is_shared(before, user):
		return
	if doc.meta.has_field("allowed_companies"):
		doc.restrict_to_companies = before.restrict_to_companies
		doc.set("allowed_companies", before.allowed_companies)

	from frappe.core.doctype.version.version import get_diff

	diff = get_diff(before, doc) or {}
	changed = {
		row[0] for kind in ("changed", "added", "removed", "row_changed") for row in diff.get(kind) or []
	}
	if changed - set(tables):
		frappe.throw(
			_("Other companies use {0} too, so only the administrator can change it.").format(
				frappe.bold(doc.get_title())
			),
			frappe.PermissionError,
		)


# giving records a company


def give_company(doc, method=None) -> None:
	"""A new customer, supplier or item belongs to the company of the person who makes it (`before_validate`)."""
	companies = get_companies()
	if companies is None:
		if not doc.is_new() or doc.get("restrict_to_companies") or not must_have_company():
			return
	elif not doc.is_new():
		before = doc.get_doc_before_save()
		if doc.get("restrict_to_companies") or not before or not before.get("restrict_to_companies"):
			return
	if doc.get("restrict_to_companies") and doc.get("allowed_companies"):
		return

	default = frappe.defaults.get_user_default("Company")
	if companies and default not in companies:
		default = companies[0]
	if not default:
		return
	doc.restrict_to_companies = 1
	group = [name for name in get_group(default) if companies is None or name in companies]
	doc.set("allowed_companies", [{"company": name} for name in group])


def get_group(company: str) -> list[str]:
	"""The company with the companies it belongs to and those that belong to it."""
	lft, rgt = frappe.db.get_value("Company", company, ["lft", "rgt"]) or (None, None)
	if lft is None:
		return []
	table = frappe.qb.DocType("Company")
	return (
		frappe.qb.from_(table)
		.select(table.name)
		.where(
			((table.lft >= lft) & (table.rgt <= rgt))
			| ((table.lft < lft) & (table.rgt > rgt))
			| (table.name == company)
		)
		.orderby(table.lft)
		.run(pluck=True)
	)


def keeps_companies_apart() -> bool:
	return bool(cint(frappe.db.get_single_value("Global Defaults", "keep_companies_apart", cache=True)))


def must_have_company() -> bool:
	"""Whether everything needs a company: there are several, and they are kept apart."""
	return keeps_companies_apart() and len(get_roots()) > 1


def get_roots() -> list[str]:
	return frappe.get_all(
		"Company", filters={"parent_company": ("is", "not set")}, pluck="name", order_by="creation"
	)


def after_insert_company(doc, method=None) -> None:
	"""With the second company, the first one gets the records and the people that were there (`Company` hook)."""
	clear_limits()
	if doc.parent_company or not keeps_companies_apart():
		return
	others = [name for name in get_roots() if name != doc.name]
	if len(others) == 1:
		give_unassigned_records(others[0])
		give_unassigned_people(others[0])


def give_unassigned_records(company: str) -> None:
	companies = get_group(company)
	for doctype in MASTERS:
		table = frappe.qb.DocType(doctype)
		unassigned = IfNull(table.restrict_to_companies, 0) == 0
		names = frappe.qb.from_(table).select(table.name).where(unassigned).run(pluck=True)
		if not names:
			continue
		frappe.db.delete("Company Restriction", {"parenttype": doctype, "parent": ("in", names)})
		fields = ["name", "parent", "parenttype", "parentfield", "idx", "company", "owner", "modified_by"]
		frappe.db.bulk_insert(
			"Company Restriction",
			fields,
			[
				(
					frappe.generate_hash(length=10),
					name,
					doctype,
					"allowed_companies",
					idx,
					allowed,
					"Administrator",
					"Administrator",
				)
				for name in names
				for idx, allowed in enumerate(companies, 1)
			],
		)
		frappe.qb.update(table).set(table.restrict_to_companies, 1).where(unassigned).run()
		frappe.clear_document_cache(doctype)


def get_unassigned_people() -> list[str]:
	"""People of the main screens who are neither limited to a company nor administrators."""
	users = frappe.get_all(
		"User",
		filters={"user_type": "System User", "name": ("not in", frappe.STANDARD_USERS)},
		pluck="name",
	)
	limits = get_limits()
	return [user for user in users if user not in limits and ADMIN_ROLE not in frappe.get_roles(user)]


def give_unassigned_people(company: str) -> None:
	for user in get_unassigned_people():
		limit_to_companies(user, [company])


def limit_to_companies(user: str, companies: list[str]) -> None:
	"""Limit someone to these companies and no others."""
	if ADMIN_ROLE in frappe.get_roles(user):
		frappe.throw(
			_(
				"{0} is a System Manager, who can lift any limit. Take that role away first, and give them the role profile {1}."
			).format(
				frappe.bold(frappe.db.get_value("User", user, "full_name") or user),
				frappe.bold(_(OWNER_PROFILE)),
			)
		)
	for name, value in frappe.get_all(
		"User Permission",
		filters={"user": user, "allow": "Company"},
		fields=["name", "for_value"],
		as_list=True,
	):
		if value not in companies:
			frappe.delete_doc("User Permission", name, ignore_permissions=True, force=True)
	for idx, company in enumerate(companies):
		if frappe.db.exists("User Permission", {"user": user, "allow": "Company", "for_value": company}):
			continue
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": user,
				"allow": "Company",
				"for_value": company,
				"apply_to_all_doctypes": 1,
				"is_default": int(idx == 0 and len(companies) > 1),
			}
		).insert(ignore_permissions=True)
	clear_limits()


# who can become what


def check_user(doc, method=None) -> None:
	"""Someone limited to a company cannot get a role that lifts the limit (`User` hook)."""
	if doc.name in frappe.STANDARD_USERS:
		return
	roles = {row.role for row in doc.roles}
	if OWNER_ROLE in roles and ADMIN_ROLE in roles and not is_limited(doc.name):
		# someone who was given every role runs the site, and has no company that could be missing
		doc.set("roles", [row for row in doc.roles if row.role != OWNER_ROLE])
	if (not doc.is_new() and is_limited(doc.name)) and (extra := roles & SITE_ROLES):
		before = doc.get_doc_before_save()
		if new := extra - {row.role for row in before.roles} if before else extra:
			frappe.throw(
				_(
					"{0} is limited to a company and cannot have these roles, which reach every company: {1}"
				).format(frappe.bold(doc.full_name or doc.name), ", ".join(_(role) for role in sorted(new)))
			)


def check_share(doc, method=None) -> None:
	"""People share with their own company only (`DocShare` hook)."""
	user = frappe.session.user
	if doc.flags.ignore_share_permission or not is_limited(user):
		return
	if cint(doc.everyone) or doc.user not in get_colleagues(user):
		frappe.throw(_("You can share with people of your company only."), frappe.PermissionError)


def check_company(doc, method=None) -> None:
	"""Only the administrator suspends a company (`Company` hook)."""
	before = doc.get_doc_before_save()
	was = (cint(before.suspended), before.suspended_because or "") if before else (0, "")
	if was != (cint(doc.suspended), doc.suspended_because or "") and not is_administrator():
		frappe.throw(_("Only the administrator can suspend a company."), frappe.PermissionError)


def check_not_suspended(doc, method=None) -> None:
	"""Nothing is written in the books of a suspended company (`*` hook)."""
	if doc.doctype == "Company" or doc.meta.istable or not is_limited():
		return
	df = doc.meta.get_field("company")
	if not df or df.options != "Company" or not (company := doc.get("company")):
		return
	if cint(frappe.get_cached_value("Company", company, "suspended")):
		frappe.throw(_("{0} is suspended. Please contact {1}.").format(frappe.bold(company), get_contact()))


# every request


class NoCompany(HTTPException):
	code = 403


class GoToStartPage(HTTPException):
	code = 302


ALWAYS_OPEN = frozenset(
	{"login", "logout", "api/method/login", "api/method/logout", "api/method/frappe.client.logout"}
)

REPORTS = (
	"frappe.desk.query_report.run",
	"frappe.desk.query_report.export_query",
	"frappe.desk.query_report.background_enqueue_run",
)

# what a request may name, besides the company itself, that belongs to one company
COMPANY_RECORDS = {
	"account": "Account",
	"bank_account": "Bank Account",
	"cost_center": "Cost Center",
	"employee": "Employee",
	"project": "Project",
	"warehouse": "Warehouse",
}


def check_request() -> None:
	"""Stop people without a company that is open, and requests about another company (`auth_hooks`)."""
	user = frappe.session.user
	if user in ("Administrator", "Guest"):
		return
	companies = get_companies(user)
	path = frappe.request.path.strip("/")
	if path in ALWAYS_OPEN or path.startswith(("assets/", "files/")):
		return
	if companies is None and not is_administrator(user) and lacks_company(user):
		# someone whose company is missing must not see every company
		stop(_("No company yet"), _("Your login is not connected to a company."))
	if companies is not None and not any_open(companies):
		reason = companies and frappe.get_cached_value("Company", companies[0], "suspended_because")
		stop(
			_("This company is suspended") if companies else _("No company yet"),
			reason or _("Your data is safe. Please contact us to use it again."),
		)
	if companies is not None:
		check_company_asked_for(companies)
	if path in ("desk", "app") and frappe.request.method == "GET" and not frappe.request.query_string:
		if start_page := get_start_page():
			raise GoToStartPage(response=redirect(start_page))


def lacks_company(user: str) -> bool:
	if frappe.get_cached_value("User", user, "user_type") != "System User":
		return False
	return OWNER_ROLE in frappe.get_roles(user) or must_have_company()


def any_open(companies: tuple[str, ...]) -> bool:
	return any(not cint(frappe.get_cached_value("Company", company, "suspended")) for company in companies)


def check_company_asked_for(companies: tuple[str, ...]) -> None:
	"""Many functions answer about the company, account or warehouse they are given, and leave it to the screens to offer
	the right ones. Refuse those of other companies here, once for all."""
	asked = {key: set() for key in ("company", *COMPANY_RECORDS)}
	for key, value in frappe.form_dict.items():
		if isinstance(value, str) and value[:1] in "[{":
			try:
				value = json.loads(value)
			except ValueError:
				continue
		if key in asked:
			collect(value, asked[key])
		elif key in ("filters", "args", "ctx", "kwargs", "doc", "docs") and isinstance(value, dict):
			for field, names in asked.items():
				collect(value.get(field), names)

	foreign = {name for name in asked["company"] - set(companies) if frappe.db.exists("Company", name)}
	if frappe.request.path.rstrip("/").endswith(REPORTS):
		choose_company_of_report(companies)
	for field, doctype in COMPANY_RECORDS.items():
		if asked[field]:
			foreign.update(
				frappe.get_all(
					doctype,
					filters={"name": ("in", sorted(asked[field])), "company": ("not in", [*companies, ""])},
					pluck="name",
				)
			)
	if foreign:
		frappe.throw(
			_("You have no access to {0}.").format(", ".join(map(escape_html, sorted(foreign)))),
			frappe.PermissionError,
		)


def choose_company_of_report(companies: tuple[str, ...]) -> None:
	"""Some reports show every company until one is chosen. Choose the one the person works in."""
	filters = frappe.parse_json(frappe.form_dict.get("filters") or {})
	if isinstance(filters, dict) and not filters.get("company") and companies:
		default = frappe.defaults.get_user_default("Company")
		filters["company"] = default if default in companies else companies[0]
		frappe.form_dict.filters = json.dumps(filters)


def collect(value, names: set[str]) -> None:
	if isinstance(value, str) and value:
		names.add(value)
	elif isinstance(value, list):
		names.update(entry for entry in value if entry and isinstance(entry, str))


def get_contact() -> str:
	from erpnext.setup.site_plan import get_support_contact

	return get_support_contact()


def stop(title: str, reason: str) -> None:
	if frappe.local.is_ajax or frappe.request.path.startswith("/api/"):
		message = json.dumps({"title": title, "message": escape_html(reason), "indicator": "red"})
		response = Response(
			json.dumps({"exc_type": "PermissionError", "_server_messages": json.dumps([message])}),
			mimetype="application/json",
			status=403,
		)
	else:
		html = frappe.get_template("templates/includes/site_suspended.html").render(
			{
				"title": title,
				"reason": reason,
				"contact": get_contact(),
				"support_email": SUPPORT_EMAIL,
				"product": PRODUCT,
				"icon": ICON,
				"lang": frappe.local.lang,
				"sign_out": True,
			}
		)
		response = Response(html, mimetype="text/html", status=403)
	raise NoCompany(response=response)


# the start page, the menu and the screens

# the section where the people of a role profile work
START_PAGES = {
	"Accounts": "/desk/accounts",
	"Sales": "/desk/sales",
	"Purchase": "/desk/purchases",
	"Inventory": "/desk/stock",
	"Manufacturing": "/desk/manufacturing",
	"HR": "/desk/employees",
}
HOME = "/desk/home"
COMPANIES_PAGE = "/desk/companies"


def get_start_page() -> str | None:
	"""Where someone arrives after login (`start_page` hook). A page they chose themselves comes first."""
	user = frappe.session.user
	if user == "Guest" or not frappe.is_setup_complete():
		return None
	person = frappe.get_cached_doc("User", user)
	if person.user_type != "System User" or person.default_workspace or person.default_app:
		return None

	from erpnext.owner_panel.access import is_owner_site

	if is_administrator(user):
		return "/desk/owner-panel" if is_owner_site() else COMPANIES_PAGE
	profiles = [row.role_profile for row in person.role_profiles]
	return START_PAGES.get(profiles[0], HOME) if len(profiles) == 1 else HOME


def get_hidden_menu_entries() -> tuple[dict, dict]:
	"""Entries of the menu, and screens in search, that are of no use to someone limited to a company."""
	from erpnext.setup.module_switches import get_menu_entries

	rows, screens, kept, folders = {}, {}, set(), {}
	for entry in get_menu_entries():
		if entry.is_folder:
			folders[(entry.sidebar, entry.folder)] = entry.key
			continue
		kind, name = entry.screen or (None, None)
		overview = entry.sidebar == "Settings" and entry.screen == ("Workspace", "Settings")
		if overview or (
			kind == "DocType"
			and (name in ("User", "Role", "Business Type", "Email Account") or is_site_setting(name))
		):
			rows.setdefault(entry.sidebar, []).append(entry.key)
			if not overview:
				screens.setdefault(kind, set()).add(name)
		else:
			kept.add((entry.sidebar, entry.folder))
	for place, key in folders.items():
		if place[0] in rows and place not in kept:
			rows[place[0]].append(key)
	return rows, {kind: sorted(names) for kind, names in screens.items()}


def add_to_boot(bootinfo) -> None:
	user = frappe.session.user
	if user == "Guest":
		return

	companies = get_companies(user)
	bootinfo.company_access = {
		"limited": companies is not None,
		"administrator": is_administrator(user),
		"owner": OWNER_ROLE in frappe.get_roles(user),
		"companies": frappe.get_all("Company", pluck="name", order_by="name")
		if companies is None
		else list(companies),
		"start_page": get_start_page(),
	}
	if companies is None:
		return

	bootinfo.docs = [
		doc for doc in bootinfo.docs if doc.get("doctype") != ":Company" or doc.get("name") in companies
	]
	if bootinfo.sysdefaults.get("company") not in companies:
		bootinfo.sysdefaults.company = companies[0] if companies else None
	for right in ("can_create", "can_delete", "can_import"):
		if rights := bootinfo.user.get(right):
			bootinfo.user[right] = [
				name for name in rights if name != "Company" and not is_site_setting(name)
			]
	if rights := bootinfo.user.get("can_write"):
		bootinfo.user.can_write = [name for name in rights if not is_site_setting(name)]

	rows, screens = get_hidden_menu_entries()
	hidden = bootinfo.get("switched_off") or {"rows": {}, "screens": {}}
	bootinfo.switched_off = {
		"rows": {
			name: [*hidden["rows"].get(name, []), *rows.get(name, [])] for name in {*hidden["rows"], *rows}
		},
		"screens": {
			kind: [*hidden["screens"].get(kind, []), *screens.get(kind, [])]
			for kind in {*hidden["screens"], *screens}
		},
	}


@frappe.whitelist()
def get_names_for_mentions(search_term: str, page_length: int = 10):
	from frappe.desk.search import get_names_for_mentions

	names = get_names_for_mentions(search_term, page_length)
	if not is_limited():
		return names
	colleagues = get_colleagues(frappe.session.user)
	return [row for row in names if row.get("id") in colleagues]


# set up


def create_owner_role() -> None:
	"""The role and the role profile of a company owner. What the administrator adds to the profile stays."""
	if not frappe.db.exists("Role", OWNER_ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": OWNER_ROLE, "desk_access": 1}).insert(
			ignore_permissions=True
		)
	if frappe.db.exists("Role Profile", OWNER_PROFILE):
		return
	roles = [OWNER_ROLE, *(role for role in OWNER_ROLES if frappe.db.exists("Role", role))]
	frappe.get_doc(
		{
			"doctype": "Role Profile",
			"role_profile": OWNER_PROFILE,
			"roles": [{"role": role} for role in roles],
		}
	).insert(ignore_permissions=True)


def let_owners_make_letter_heads() -> None:
	from frappe.permissions import add_permission, update_permission_property

	if frappe.db.exists("Custom DocPerm", {"parent": "Letter Head", "role": OWNER_ROLE}):
		return
	add_permission("Letter Head", OWNER_ROLE, 0)
	for right in ("write", "create", "delete"):
		update_permission_property("Letter Head", OWNER_ROLE, 0, right, 1)


OWNER_ROLES = (
	"Accounts Manager",
	"Accounts User",
	"Auditor",
	"Analytics",
	"Delivery Manager",
	"Delivery User",
	"Expense Approver",
	"Fleet Manager",
	"Fulfillment User",
	"HR Manager",
	"HR User",
	"Interviewer",
	"Item Manager",
	"Leave Approver",
	"Maintenance Manager",
	"Maintenance User",
	"Manufacturing Manager",
	"Manufacturing User",
	"Marketing Manager",
	"Projects Manager",
	"Projects User",
	"Purchase Manager",
	"Purchase Master Manager",
	"Purchase User",
	"Quality Manager",
	"Sales Manager",
	"Sales Master Manager",
	"Sales User",
	"Shop Floor Manager",
	"Shop Floor User",
	"Stock Manager",
	"Stock User",
	"Support Team",
)


def set_up() -> None:
	"""New sites keep companies apart. One that has several already goes on as it is, until somebody decides."""
	create_owner_role()
	let_owners_make_letter_heads()
	if len(get_roots()) < 2:
		frappe.db.set_single_value("Global Defaults", "keep_companies_apart", 1)
