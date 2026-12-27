# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

"""Turns a site into the owner's site, and keeps what the panel needs there up to date."""

import frappe
from frappe import _

from erpnext.owner_panel.access import ROLE, is_owner_site
from erpnext.owner_panel.legal import DRAFTS, fill_in_drafts
from erpnext.setup.branding import COMPANY, SUPPORT_EMAIL
from erpnext.setup.module_switches import PARTS, SECTIONS

# what customers see until the owner writes something else, such as a phone number
SUPPORT_CONTACT = f"{COMPANY}, {SUPPORT_EMAIL}"

# Addresses that would mislead people or are commonly needed for something else. The owner can change them.
RESERVED_ADDRESSES = (
	"www",
	"admin",
	"api",
	"app",
	"billing",
	"blog",
	"cloud",
	"dev",
	"docs",
	"erp",
	"ftp",
	"help",
	"mail",
	"owner",
	"signup",
	"smtp",
	"status",
	"support",
	"test",
)


def make_owner_site(
	base_domain: str, use_https: bool = True, port: int = 0, country: str | None = None
) -> None:
	"""Prepare the current site. `is_owner_site` must already be in its config."""
	if not is_owner_site():
		frappe.throw(_("Set is_owner_site in the config of this site first."))

	sync_plan_modules()

	settings = frappe.get_single("Owner Panel Settings")
	settings.base_domain = base_domain
	settings.use_https = int(use_https)
	settings.port = port
	if country:
		settings.default_country = country
	if not settings.reserved_addresses:
		settings.reserved_addresses = "\n".join(RESERVED_ADDRESSES)
	if not settings.support_contact:
		settings.support_contact = SUPPORT_CONTACT
	fill_in_drafts(settings)
	settings.flags.ignore_permissions = True
	settings.save()

	# an account on the owner's site is not how an organization signs up
	frappe.db.set_single_value("Website Settings", "disable_signup", 1)

	# Administrator gets every role
	frappe.get_doc("User", "Administrator").add_roles(ROLE)
	frappe.clear_cache()


def finish_first_setup(country: str | None = None) -> None:
	"""Skip the setup wizard on a new site that only runs the owner panel, and switch off the other modules.
	The owner can switch them on in Module Settings."""
	if frappe.is_setup_complete() or frappe.db.count("Company"):
		return

	if country:
		set_region(country)
	for app in frappe.get_installed_apps():
		frappe.db.set_value("Installed Application", {"app_name": app}, "is_setup_complete", 1)
	frappe.db.set_single_value("System Settings", "setup_complete", 1)
	for switch in (*SECTIONS, *PARTS):
		frappe.db.set_single_value("Module Settings", switch, 0)
	frappe.clear_cache()


def set_support_contact() -> None:
	if not frappe.db.get_single_value("Owner Panel Settings", "support_contact"):
		frappe.db.set_single_value("Owner Panel Settings", "support_contact", SUPPORT_CONTACT)


def set_region(country: str) -> None:
	"""The country with its time zone and currency, for a site without them."""
	from frappe.geo.country_info import get_country_info

	info = get_country_info(country)
	settings = frappe.get_single("System Settings")
	settings.update(
		{
			"country": country,
			"time_zone": (info.get("timezones") or [settings.time_zone])[0],
			"currency": info.get("currency") or settings.currency,
			"language": settings.language or "en",
		}
	)
	settings.flags.ignore_mandatory = True
	settings.flags.ignore_permissions = True
	settings.save()


def after_migrate() -> None:
	if is_owner_site():
		sync_plan_modules()
		add_legal_drafts()


def add_legal_drafts() -> None:
	settings = frappe.get_single("Owner Panel Settings")
	fill_in_drafts(settings)
	for field in DRAFTS:
		if settings.get(field) != frappe.db.get_single_value(settings.doctype, field):
			frappe.db.set_single_value(settings.doctype, field, settings.get(field))


def sync_plan_modules() -> None:
	"""One Plan Module for each switch of Module Settings."""
	meta = frappe.get_meta("Module Settings")
	switches = [(switch, None) for switch in SECTIONS]
	switches += [(switch, part.section) for switch, part in PARTS.items()]
	for position, (switch, section) in enumerate(switches, 1):
		if frappe.db.exists("Plan Module", switch):
			doc = frappe.get_doc("Plan Module", switch)
		else:
			doc = frappe.new_doc("Plan Module", switch=switch)
		doc.update({"title": meta.get_label(switch), "part_of": section, "idx": position})
		doc.save(ignore_permissions=True)
