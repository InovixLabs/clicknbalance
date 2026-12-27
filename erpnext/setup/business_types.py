"""Business types: trading, retail and so on, each with the modules it needs.

A company picks one or more types. The menu is shared by all companies of a site, so a module is needed as
long as any company needs it. Choosing types for a company only ever switches modules on. Switching off is
left to the administrator, who sees the changes in Module Settings first, and to the setup of a new site.

The types are ordinary records: a user can change what a type needs, or add types.
"""

import frappe
from frappe import N_, _
from frappe.utils import cint

from erpnext.setup.module_switches import PARTS, SECTIONS

SWITCHES = (*SECTIONS, *PARTS)

# what every business does, whatever it sells
COMMON = (
	"sales",
	"purchases",
	"accounts",
	"assets",
	"employees",
	"payroll",
	"expenses",
	"hiring",
	"performance",
	"training",
)

READY_MADE = {
	N_("Trading"): (N_("Buys goods and sells them to other businesses"), ("stock", "crm")),
	N_("Retail"): (N_("Sells to the public in shops"), ("stock", "point_of_sale")),
	N_("Manufacturing"): (
		N_("Makes the goods it sells"),
		("stock", "crm", "manufacturing", "subcontracting", "quality"),
	),
	N_("Services"): (N_("Sells work, projects or support"), ("crm", "projects", "support")),
}


def create_ready_made_types():
	for name, (description, switches) in READY_MADE.items():
		if frappe.db.exists("Business Type", name):
			continue
		frappe.get_doc(
			{
				"doctype": "Business Type",
				"business_type_name": name,
				"description": description,
				**{switch: 1 for switch in (*COMMON, *switches)},
			}
		).insert(ignore_permissions=True)


def get_types_of_companies() -> dict[str, list[str]]:
	types = {company: [] for company in frappe.get_all("Company", order_by="lft", pluck="name")}
	for row in frappe.get_all(
		"Company Business Type",
		filters={"parenttype": "Company"},
		fields=["parent", "business_type"],
		order_by="idx",
	):
		if row.parent in types:
			types[row.parent].append(row.business_type)
	return types


def get_needed_switches(types) -> set[str]:
	if not types:
		return set()
	rows = frappe.get_all("Business Type", filters={"name": ("in", list(types))}, fields=list(SWITCHES))
	return {switch for switch in SWITCHES if any(row[switch] for row in rows)}


def get_plan(types_of_companies: dict[str, list[str]]) -> dict:
	"""What Module Settings would become. While a company has no type, nobody knows what it needs, so
	nothing is switched off."""
	settings = frappe.get_single("Module Settings")
	current = {switch for switch in SWITCHES if cint(settings.get(switch))}
	needed = get_needed_switches({name for types in types_of_companies.values() for name in types})
	without_type = [company for company, types in types_of_companies.items() if not types]
	target = current | needed if without_type or not needed else needed
	return {"on": target, "current": current, "without_type": without_type}


def set_switches(on: set[str]):
	settings = frappe.get_single("Module Settings")
	settings.update({switch: cint(switch in on) for switch in SWITCHES})
	settings.flags.ignore_permissions = True
	settings.save()


@frappe.whitelist()
def get_companies() -> dict:
	frappe.has_permission("Module Settings", "write", throw=True)
	return {
		"companies": get_types_of_companies(),
		"types": frappe.get_all(
			"Business Type", fields=["name", "description"], order_by="creation", limit_page_length=0
		),
	}


@frappe.whitelist()
def preview(companies: str | dict) -> dict:
	"""The modules that would be switched on and off, by label."""
	frappe.has_permission("Module Settings", "write", throw=True)
	plan = get_plan(read_choice(companies))
	meta = frappe.get_meta("Module Settings")

	def labels(switches):
		return [_(meta.get_label(switch)) for switch in SWITCHES if switch in switches]

	return {
		"switch_on": labels(plan["on"] - plan["current"]),
		"switch_off": labels(plan["current"] - plan["on"]),
		"without_type": plan["without_type"],
	}


@frappe.whitelist(methods=["POST"])
def apply(companies: str | dict):
	"""Save the types of the companies and switch the modules on and off to match."""
	frappe.has_permission("Module Settings", "write", throw=True)
	chosen = read_choice(companies)
	for company, types in get_types_of_companies().items():
		if set(types) == set(chosen[company]):
			continue
		doc = frappe.get_doc("Company", company)
		doc.set("business_types", [{"business_type": name} for name in chosen[company]])
		doc.save()
	set_switches(get_plan(chosen)["on"])


def read_choice(companies: str | dict) -> dict[str, list[str]]:
	"""The chosen types of every company. A company that was not sent keeps the types it has."""
	chosen = frappe.parse_json(companies) or {}
	return {
		company: list(dict.fromkeys(chosen.get(company, types) or []))
		for company, types in get_types_of_companies().items()
	}


def switch_on_for_company(doc, method=None):
	"""Switch on what the types added to a company need (`on_update` of Company)."""
	before = doc.get_doc_before_save()
	had = {row.business_type for row in (before.get("business_types") if before else None) or []}
	added = {row.business_type for row in doc.get("business_types") or []} - had
	if not added:
		return

	settings = frappe.get_single("Module Settings")
	missing = {switch for switch in get_needed_switches(added) if not cint(settings.get(switch))}
	if not missing:
		return

	set_switches({switch for switch in SWITCHES if cint(settings.get(switch))} | missing)
	labels = [_(settings.meta.get_label(switch)) for switch in SWITCHES if switch in missing]
	frappe.msgprint(
		_("Switched on in the menu: {0}. Reload the page to see them.").format(", ".join(labels)),
		alert=True,
	)


def set_up_new_site(args):
	"""The last step of the setup wizard: a new site starts with only the modules its company needs."""
	types = [name for name in read_types(args) if frappe.db.exists("Business Type", name)]
	if types:
		set_switches(get_needed_switches(types))


def read_types(args) -> list[str]:
	types = (args or {}).get("business_types") or []
	return frappe.parse_json(types) if isinstance(types, str) else types
