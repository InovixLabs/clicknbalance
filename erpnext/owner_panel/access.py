# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

"""Keeps the owner panel to the owner's site.

Every site runs the same code, so the records of the owner panel exist on the customers' sites too, empty.
What makes a site the owner's is `is_owner_site` in its `site_config.json`, a file on the server that nobody
can change from inside a site. Everywhere else the panel is hidden and refuses to work.
"""

import frappe
from frappe import _
from frappe.utils import cint

MODULE = "Owner Panel"
ROLE = "Platform Owner"


def is_owner_site() -> bool:
	return cint(frappe.conf.get("is_owner_site")) == 1


def ensure_owner_site() -> None:
	if not is_owner_site():
		frappe.throw(_("This is not available on this site."), frappe.PermissionError)


def has_permission(doc, ptype=None, user=None, debug=False) -> bool:
	return is_owner_site()


def get_permission_query_conditions(user=None, doctype=None) -> str:
	return "" if is_owner_site() else "1 = 0"


def get_home_page(user: str) -> str | None:
	"""Visitors of the owner's site see the sign-up page first, unless Website Settings names another page."""
	if user == "Guest" and is_owner_site() and not frappe.get_website_settings("home_page"):
		return "signup"
