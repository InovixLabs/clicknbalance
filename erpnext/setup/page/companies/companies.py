# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

"""The administrator's list of companies."""

import frappe
from frappe import _
from frappe.query_builder.functions import Sum
from frappe.utils import cint, flt, getdate, nowdate

from erpnext.setup.company_access import (
	ADMIN_ROLE,
	OWNER_PROFILE,
	OWNER_ROLE,
	ensure_administrator,
	get_companies,
	get_limits,
	get_unassigned_people,
	must_have_company,
)
from erpnext.setup.company_people import create_person


@frappe.whitelist()
def get_overview() -> dict:
	ensure_administrator()
	companies = frappe.get_all(
		"Company",
		fields=[
			"name",
			"abbr",
			"default_currency",
			"country",
			"parent_company",
			"suspended",
			"suspended_because",
		],
		order_by="suspended, name",
	)
	sales = get_sales()
	parties = get_party_balances()
	money = get_money()
	people = get_people_of_companies()
	for company in companies:
		company.sales = flt(sales.get(company.name))
		company.receivable = flt(parties.get((company.name, "Customer")))
		company.payable = -flt(parties.get((company.name, "Supplier")))
		company.money = flt(money.get(company.name))
		company.update(people.get(company.name) or {"owners": [], "users": 0, "last_active": None})
	return {
		"companies": companies,
		"since": get_year_start(),
		"unsafe": get_emails([user for user in get_limits() if ADMIN_ROLE in frappe.get_roles(user)]),
		"unassigned": get_emails(get_unassigned_people() if must_have_company() else []),
	}


def get_emails(users: list[str]) -> list[str]:
	return (
		frappe.get_all("User", filters={"name": ("in", users), "enabled": 1}, pluck="email", order_by="email")
		if users
		else []
	)


def get_year_start() -> str:
	from erpnext.accounts.utils import get_fiscal_years

	years = get_fiscal_years(nowdate(), raise_on_missing=False)
	return str(years[0][1] if years else getdate().replace(month=1, day=1))


def get_sales() -> dict[str, float]:
	invoice = frappe.qb.DocType("Sales Invoice")
	return dict(
		frappe.qb.from_(invoice)
		.select(invoice.company, Sum(invoice.base_net_total))
		.where((invoice.docstatus == 1) & (invoice.posting_date >= get_year_start()))
		.groupby(invoice.company)
		.run()
	)


def get_party_balances() -> dict[tuple[str, str], float]:
	entry = frappe.qb.DocType("GL Entry")
	return {
		(company, party_type): balance
		for company, party_type, balance in frappe.qb.from_(entry)
		.select(entry.company, entry.party_type, Sum(entry.debit - entry.credit))
		.where((entry.is_cancelled == 0) & entry.party_type.isin(["Customer", "Supplier"]))
		.groupby(entry.company, entry.party_type)
		.run()
	}


def get_money() -> dict[str, float]:
	entry = frappe.qb.DocType("GL Entry")
	account = frappe.qb.DocType("Account")
	return dict(
		frappe.qb.from_(entry)
		.join(account)
		.on(account.name == entry.account)
		.select(entry.company, Sum(entry.debit - entry.credit))
		.where((entry.is_cancelled == 0) & account.account_type.isin(["Bank", "Cash"]))
		.groupby(entry.company)
		.run()
	)


def get_people_of_companies() -> dict[str, dict]:
	limits = get_limits()
	if not limits:
		return {}
	users = frappe.get_all(
		"User",
		filters={"name": ("in", list(limits)), "enabled": 1, "user_type": "System User"},
		fields=["name", "email", "full_name", "last_active"],
	)
	owners = set(
		frappe.get_all("Has Role", filters={"parenttype": "User", "role": OWNER_ROLE}, pluck="parent")
	)
	companies = {}
	for user in users:
		for company in limits[user.name]:
			row = companies.setdefault(company, {"owners": [], "users": 0, "last_active": None})
			row["users"] += 1
			if user.name in owners:
				row["owners"].append({"email": user.email, "full_name": user.full_name})
			if user.last_active and (not row["last_active"] or user.last_active > row["last_active"]):
				row["last_active"] = user.last_active
	return companies


@frappe.whitelist(methods=["POST"])
def add_company(
	company_name: str,
	abbr: str,
	country: str,
	currency: str,
	business_types: list | str | None = None,
	owner_email: str | None = None,
	owner_name: str | None = None,
	send_email: int | str | bool = 1,
) -> dict:
	"""A new company with its accounts, and the login of its owner."""
	ensure_administrator()
	company = frappe.new_doc("Company")
	company.update(
		{
			"company_name": company_name.strip(),
			"abbr": abbr.strip(),
			"country": country,
			"default_currency": currency,
			"create_chart_of_accounts_based_on": "Standard Template",
		}
	)
	for name in frappe.parse_json(business_types) if business_types else []:
		company.append("business_types", {"business_type": name})
	company.insert()

	owner = None
	if owner_email:
		owner = create_person(
			owner_email,
			owner_name or owner_email.split("@")[0],
			OWNER_PROFILE,
			[company.name],
			bool(cint(send_email)),
		)
	return {"company": company.name, "owner": owner}


@frappe.whitelist(methods=["POST"])
def open_company(company: str) -> str:
	"""Work in this company from now on. Also the switch of people who have several companies."""
	companies = get_companies()
	if not frappe.db.exists("Company", company) or (companies is not None and company not in companies):
		frappe.throw(_("Choose one of your companies."), frappe.PermissionError)
	frappe.defaults.set_user_default("company", company)
	return company


@frappe.whitelist(methods=["POST"])
def suspend_company(company: str, reason: str | None = None) -> None:
	set_suspended(company, 1, reason)


@frappe.whitelist(methods=["POST"])
def reactivate_company(company: str) -> None:
	set_suspended(company, 0)


def set_suspended(company: str, suspended: int, reason: str | None = None) -> None:
	ensure_administrator()
	doc = frappe.get_doc("Company", company)
	doc.db_set({"suspended": suspended, "suspended_because": reason if suspended else None})
	doc.add_comment("Info", _("Suspended") if suspended else _("Reactivated"))
