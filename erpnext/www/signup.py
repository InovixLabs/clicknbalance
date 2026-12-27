# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

"""The page where an organization signs up. It exists on the owner's site only."""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_to_date, cint, fmt_money, now_datetime, validate_email_address
from frappe.utils.password_strength import test_password_strength

from erpnext.owner_panel.access import is_owner_site
from erpnext.owner_panel.doctype.customer_site.customer_site import validate_web_address
from erpnext.owner_panel.legal import get_legal_links
from erpnext.setup.branding import COMPANY, PRODUCT
from erpnext.setup.site_plan import find_email

no_cache = 1

MIN_PASSWORD_SCORE = 2


def get_context(context):
	ensure_page_exists()
	settings = frappe.get_cached_doc("Owner Panel Settings")
	context.settings = settings
	context.title = settings.signup_title or _("Sign Up")
	context.no_breadcrumbs = True
	context.confirm_key = frappe.form_dict.get("confirm") or ""
	context.progress_key = frappe.form_dict.get("key") or ""
	context.open = is_open()
	context.legal_links = get_legal_links()
	context.company = COMPANY
	context.product = PRODUCT
	context.support_email = find_email(settings.support_contact)
	context.metatags = {
		"title": context.title,
		"description": settings.signup_text or "",
		"image": "/assets/erpnext/images/clicknbalance-logo.png",
	}
	context.plans = get_plans()
	context.countries = frappe.get_all("Country", pluck="name", order_by="name")
	return context


def ensure_page_exists():
	if not is_owner_site():
		raise frappe.PageDoesNotExistError


def is_open() -> bool:
	settings = frappe.get_cached_doc("Owner Panel Settings")
	if not settings.allow_signups or not settings.base_domain:
		return False
	return not settings.max_sites or count_sites() < settings.max_sites


def count_sites() -> int:
	return frappe.db.count("Customer Site", {"status": ("!=", "Removed")})


def get_plans() -> list[dict]:
	plans = frappe.get_all(
		"Site Plan",
		{"enabled": 1, "show_on_signup": 1},
		["name", "description", "price", "currency", "billing_period", "trial_days", "max_users"],
		order_by="position, name",
	)
	for plan in plans:
		period = _("month") if plan.billing_period == "Month" else _("year")
		plan.price_text = (
			_("{0} per {1}").format(fmt_money(plan.price, currency=plan.currency), period)
			if plan.price
			else _("Free")
		)
		facts = []
		if plan.trial_days:
			facts.append(_("{0} days free trial").format(plan.trial_days))
		facts.append(
			_("Up to {0} users").format(plan.max_users) if plan.max_users else _("Any number of users")
		)
		plan.facts = " · ".join(facts)
	return plans


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=60)
def check_address(web_address: str) -> dict:
	"""Whether an address is free, while it is being typed."""
	ensure_page_exists()
	try:
		validate_web_address(web_address.strip().lower())
	except frappe.ValidationError as error:
		frappe.clear_messages()
		return {"free": False, "message": frappe.utils.strip_html(str(error))}
	return {"free": True}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 60)
def sign_up(
	organization: str,
	web_address: str,
	contact_name: str,
	email: str,
	password: str,
	country: str,
	plan: str,
	phone: str | None = None,
	accept_terms: bool | int | str = 0,
) -> dict:
	ensure_page_exists()
	settings = frappe.get_cached_doc("Owner Panel Settings")

	# one at a time, so that the limits below hold when many people sign up at the same moment
	frappe.db.get_value("User", "Administrator", "name", for_update=True)
	if not is_open():
		frappe.throw(_("Sign-up is closed at the moment."))
	recent = frappe.db.count("Customer Site", {"creation": (">", add_to_date(now_datetime(), hours=-1))})
	if settings.max_signups_per_hour and recent >= settings.max_signups_per_hour:
		frappe.throw(_("Many organizations are signing up right now. Please try again in an hour."))

	for value in (organization, contact_name, email, password, country, plan):
		if not (value or "").strip():
			frappe.throw(_("Please fill in every field."))
	has_terms = bool(get_legal_links())
	if has_terms and not cint(accept_terms):
		frappe.throw(_("Please accept the terms."))
	validate_email_address(email, throw=True)
	if not frappe.db.exists("Site Plan", {"name": plan, "enabled": 1, "show_on_signup": 1}):
		frappe.throw(_("Please choose a plan."))
	if test_password_strength(password, [organization, contact_name, email])["score"] < MIN_PASSWORD_SCORE:
		frappe.throw(_("Please choose a longer password that is harder to guess."))

	doc = frappe.new_doc("Customer Site")
	doc.update(
		{
			"organization": organization.strip(),
			"web_address": web_address,
			"contact_name": contact_name.strip(),
			"email": email,
			"phone": phone,
			"password": password,
			"country": country,
			"plan": plan,
			"terms_accepted_on": now_datetime() if has_terms else None,
		}
	)
	doc.flags.from_signup = True
	doc.insert(ignore_permissions=True)
	return {"key": doc.signup_key}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60 * 60)
def confirm_email(key: str) -> dict:
	ensure_page_exists()
	name = key and frappe.db.get_value("Customer Site", {"email_key": key})
	if not name:
		frappe.throw(_("This link is not valid any more. If you have confirmed already, you can sign in."))
	doc = frappe.get_doc("Customer Site", name)
	doc.confirm_email()
	return {"key": doc.signup_key}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=60)
def get_progress(key: str) -> dict:
	"""For the person who has just signed up, who holds the key."""
	ensure_page_exists()
	site = key and frappe.db.get_value(
		"Customer Site", {"signup_key": key}, ["status", "site_url", "email"], as_dict=True
	)
	if not site:
		frappe.throw(_("We could not find this sign-up."))
	if site.status in ("Trial", "Active"):
		return {"state": "ready", "url": f"{site.site_url}/login", "email": site.email}
	return {"state": {"Creating": "creating", "Waiting for Email": "email"}.get(site.status, "failed")}
