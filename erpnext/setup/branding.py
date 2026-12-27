# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

"""Puts the names, addresses and logos of the product (`core/frappe/branding.py`) on a site.

A site keeps what its administrator has filled in: a setting is changed only while it is empty or still has a value
that an earlier version shipped with.
"""

import frappe
from frappe.branding import COMPANY, PRODUCT, SOURCE_URL, SUPPORT_EMAIL

ICON = "/assets/erpnext/images/clicknbalance-icon.svg"

# pages of the companies this software comes from
FRAMEWORK_SITES = (
	"frappe.io",
	"frappecloud.com",
	"frappeframework.com",
	"erpnext.com",
	"github.com/frappe",
)

# setting: (our value, the values earlier versions shipped with)
SETTINGS = {
	("System Settings", "app_name"): (PRODUCT, ("Frappe", "ERPNext")),
	("Website Settings", "app_name"): (PRODUCT, ("Frappe", "ERPNext")),
	("System Settings", "otp_issuer_name"): (PRODUCT, ("Frappe Framework",)),
	("Navbar Settings", "app_logo"): (ICON, ()),
	("OAuth Settings", "resource_name"): (PRODUCT, ("Frappe Framework Application",)),
	("OAuth Settings", "resource_documentation"): (
		SOURCE_URL,
		("https://docs.frappe.io/framework", "https://github.com/InovixLabs/erpnext"),
	),
	("System Settings", "agent_instructions"): (
		f"The product is called {PRODUCT} and is made by {COMPANY}. Use that name when you talk to people, not "
		f"the names of the framework or the packages. For help they can write to {SUPPORT_EMAIL}.",
		(),
	),
}

# videos of the original HR setup guide
OLD_VIDEOS = (
	"https://www.youtube.com/watch?v=DXAyGCI_HKc",
	"https://www.youtube.com/watch?v=MbRXbB-Qdiw",
	"https://www.youtube.com/watch?v=Mzc0DIt_Axs",
	"https://www.youtube.com/watch?v=Q6BIhSLj_08",
	"https://www.youtube.com/watch?v=lSXTkKg7NyY",
	"https://www.youtube.com/watch?v=puBrk_2deek",
)


def apply_branding() -> None:
	"""Runs after installing and after every update, so that sites made with an earlier version get the names too."""
	for (doctype, field), (value, shipped) in SETTINGS.items():
		if not frappe.get_meta(doctype).has_field(field):
			continue
		current = frappe.db.get_single_value(doctype, field, cache=False)
		if not current or current in shipped:
			frappe.db.set_single_value(doctype, field, value)

	hide_external_help_items()
	remove_external_docs_links()
	frappe.clear_cache()


def hide_external_help_items() -> None:
	"""Only hidden, because an item may be one that the administrator added."""
	for item in frappe.get_all(
		"Navbar Item", {"parent": "Navbar Settings", "hidden": 0}, ["name", "route"], order_by=None
	):
		if is_framework_link(item.route):
			frappe.db.set_value("Navbar Item", item.name, "hidden", 1, update_modified=False)


def remove_external_docs_links() -> None:
	"""Clear the help links of forms, fields and reports that lead to other companies' documentation, also those
	that another app brings."""
	for site in FRAMEWORK_SITES:
		for doctype, field in (
			("DocType", "documentation"),
			("DocField", "documentation_url"),
			("Report", "documentation_url"),
		):
			frappe.db.set_value(doctype, {field: ("like", f"%{site}%")}, field, None, update_modified=False)


def turn_off_update_popup() -> None:
	"""The popup offers System Managers new versions of the framework. We tell customers about updates ourselves."""
	frappe.db.set_single_value("System Settings", "disable_system_update_notification", 1)


def is_framework_link(link: str | None) -> bool:
	return any(site in (link or "") for site in FRAMEWORK_SITES)
