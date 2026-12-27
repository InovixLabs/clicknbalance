# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

"""The limits of the plan on a customer's site: users, companies, modules, trial and suspension.

The owner panel writes them as `site_plan` in the `site_config.json` of the site, which nobody can change from
inside the site. A site without it, such as one that is not hosted for a customer, has no limits.
"""

import json
import re

import frappe
from frappe import _
from frappe.utils import cint, date_diff, escape_html, getdate, now_datetime
from werkzeug.exceptions import HTTPException
from werkzeug.wrappers import Response

from erpnext.setup.branding import ICON, PRODUCT, SUPPORT_EMAIL


def get_site_plan() -> frappe._dict:
	return frappe._dict(frappe.conf.get("site_plan") or {})


def get_support_contact() -> str:
	return get_site_plan().support_contact or SUPPORT_EMAIL


def get_support_email() -> str:
	return find_email(get_support_contact())


def find_email(contact: str | None) -> str:
	"""The first email address in what the owner has written, which may be a phone number too."""
	found = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", contact or "")
	return found[0] if found else SUPPORT_EMAIL


def count_users(but: str | None = None, lock: bool = False) -> int:
	"""Enabled users who can open the main screens."""
	user = frappe.qb.DocType("User")
	query = (
		frappe.qb.from_(user)
		.select(user.name)
		.where(user.enabled == 1)
		.where(user.user_type == "System User")
		.where(user.name.notin([*frappe.STANDARD_USERS, *([but] if but else [])]))
	)
	return len((query.for_update() if lock else query).run())


def count_companies(lock: bool = False) -> int:
	company = frappe.qb.DocType("Company")
	query = frappe.qb.from_(company).select(company.name)
	return len((query.for_update() if lock else query).run())


def check_user_limit(doc, method=None) -> None:
	"""Refuse one user too many (`User` hook)."""
	limit = cint(get_site_plan().max_users)
	if not limit or doc.name in frappe.STANDARD_USERS or not takes_a_place(doc):
		return

	before = doc.get_doc_before_save()
	if before and takes_a_place(before):
		return

	wait_for_others()
	if count_users(but=doc.name, lock=True) >= limit:
		throw_limit(
			_(
				"All the users of your plan are in use. The limit is {0}. Disable a user first, or ask for a larger plan."
			).format(limit)
		)


def takes_a_place(user) -> bool:
	return bool(cint(user.enabled)) and user.user_type == "System User"


def check_company_limit(doc, method=None) -> None:
	"""Refuse one company too many (`Company` hook)."""
	limit = cint(get_site_plan().max_companies)
	if not limit:
		return

	wait_for_others()
	if count_companies(lock=True) >= limit:
		throw_limit(
			_("All the companies of your plan are in use. The limit is {0}. Ask for a larger plan.").format(
				limit
			)
		)


def wait_for_others() -> None:
	"""Two people adding at the same moment would each see one place left. The counts that follow lock too,
	so that they see what the other person has just saved."""
	frappe.db.get_value("User", "Administrator", "name", for_update=True)


def throw_limit(message: str) -> None:
	message += "<br><br>" + escape_html(get_support_contact()).replace("\n", "<br>")
	frappe.throw(message, title=_("Limit of Your Plan"))


def get_switches_not_in_plan(switches) -> set[str]:
	modules = get_site_plan().modules
	return set() if modules is None else set(switches) - set(modules)


def add_to_boot(bootinfo) -> None:
	from erpnext.setup.module_switches import PARTS, SECTIONS

	plan = get_site_plan()
	if not plan:
		return

	bootinfo.site_plan = {
		"name": plan.name,
		"switches_not_in_plan": sorted(get_switches_not_in_plan((*SECTIONS, *PARTS))),
	}
	if plan.trial_ends_on:
		days_left = date_diff(plan.trial_ends_on, getdate(now_datetime()))
		if 0 <= days_left <= cint(plan.trial_notice_days):
			bootinfo.site_plan["trial_days_left"] = days_left
			bootinfo.site_plan["support_contact"] = get_support_contact()


class SiteSuspended(HTTPException):
	code = 403


def stop_if_suspended() -> None:
	"""Answer every request to a suspended site with a page that says so (`before_request` hook)."""
	plan = get_site_plan()
	if not cint(plan.suspended):
		return

	title = _("This site is suspended")
	reason = plan.suspended_because or _("Your data is safe. Please contact us to use the site again.")
	if frappe.local.is_ajax or frappe.request.path.startswith("/api/"):
		message = json.dumps({"title": title, "message": escape_html(reason), "indicator": "red"})
		response = Response(
			json.dumps({"exc_type": "SiteSuspended", "_server_messages": json.dumps([message])}),
			mimetype="application/json",
			status=403,
		)
	else:
		html = frappe.get_template("templates/includes/site_suspended.html").render(
			{
				"title": title,
				"reason": reason,
				"contact": get_support_contact(),
				"support_email": get_support_email(),
				"product": PRODUCT,
				"icon": ICON,
				"lang": frappe.local.lang,
			}
		)
		response = Response(html, mimetype="text/html", status=403)
	raise SiteSuspended(response=response)
