# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

"""The names, addresses and logos of the product, in one place, and what puts them on a site.

A site keeps what its administrator has filled in: a setting is changed only while it is empty or still has the
value the framework ships with.
"""

import re

import frappe
from frappe.utils import get_url

PRODUCT = "ClickNBalance"
COMPANY = "InovixLabs"
SUPPORT_EMAIL = "support@inovixlabs.com"
SOURCE_URL = "https://github.com/InovixLabs/erpnext"
ICON = "/assets/erpnext/images/clicknbalance-icon.svg"

# where the framework's own help, support and sales pages are
FRAMEWORK_SITES = (
	"frappe.io",
	"frappecloud.com",
	"frappeframework.com",
	"erpnext.com",
	"github.com/frappe",
)

# setting: (our value, the values the framework ships with)
SETTINGS = {
	("System Settings", "app_name"): (PRODUCT, ("Frappe", "ERPNext")),
	("Website Settings", "app_name"): (PRODUCT, ("Frappe", "ERPNext")),
	("System Settings", "otp_issuer_name"): (PRODUCT, ("Frappe Framework",)),
	("Navbar Settings", "app_logo"): (ICON, ()),
	("OAuth Settings", "resource_name"): (PRODUCT, ("Frappe Framework Application",)),
	("OAuth Settings", "resource_documentation"): (SOURCE_URL, ("https://docs.frappe.io/framework",)),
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
	"""Runs after installing and after every update, because an update brings the framework's links back."""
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
	"""The framework adds its standard items again by label, so they are hidden rather than removed."""
	for item in frappe.get_all(
		"Navbar Item", {"parent": "Navbar Settings", "hidden": 0}, ["name", "route"], order_by=None
	):
		if is_framework_link(item.route):
			frappe.db.set_value("Navbar Item", item.name, "hidden", 1, update_modified=False)


def remove_external_docs_links() -> None:
	"""Clear the help links of forms, fields and reports that lead to the framework's documentation."""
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


def add_to_boot(bootinfo) -> None:
	bootinfo.branding = {
		"product": PRODUCT,
		"company": COMPANY,
		"support_email": SUPPORT_EMAIL,
		"source_url": SOURCE_URL,
	}


class BrandedSecuritySettings:
	"""`/.well-known/security.txt` names us, not the framework's makers, until the site has its own policy and
	contacts (`extend_doctype_class`)."""

	@property
	def public_policy_section(self):
		if self.public_policy:
			return super().public_policy_section
		return f"# Read our security policy before reporting an issue\nPolicy: {get_url('/security-policy')}"

	@property
	def public_contacts_section(self):
		if self.public_contacts:
			return super().public_contacts_section
		return f"# Our security address\nContact: mailto:{SUPPORT_EMAIL}"


def set_sender_name(email) -> None:
	"""The framework signs with its own name when the server has none set (`make_email_body_message` hook)."""
	sender = email.msg_root["From"]
	if sender and (address := re.fullmatch(r'\s*"?Frappe"?\s*(<[^>]+>)\s*', str(sender))):
		email.set_header("From", f"{PRODUCT} {address[1]}")


# What the framework's page templates say about themselves. The first is the comment at the top of every page.
PAGE_MARKS = (
	b"<!-- Built on Frappe. https://frappeframework.com/ -->",
	b'<meta name="generator" content="frappe">',
)
OAUTH_DOCS = re.compile(rb'"https://docs\.frappe\.io/[^"]*"')


def clean_response(response, request) -> None:
	"""Take the framework's marks out of pages, and its documentation out of what connected programs read
	(`after_request` hook)."""
	if not response or response.direct_passthrough:
		return
	if response.mimetype == "text/html":
		data = response.get_data()
		cleaned = data
		for mark in PAGE_MARKS:
			cleaned = cleaned.replace(mark, b"", 1)
	elif request.path.startswith("/.well-known/oauth"):
		data = response.get_data()
		cleaned = OAUTH_DOCS.sub(f'"{SOURCE_URL}"'.encode(), data)
	else:
		return
	if cleaned != data:
		response.set_data(cleaned)
