# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

"""The terms and the privacy policy on the owner's site. The owner edits the texts in Owner Panel Settings, where
they start as the drafts in `legal_drafts`."""

import re
from pathlib import Path

import frappe
from frappe import _
from frappe.utils import cint, get_url

from erpnext.owner_panel.access import ROLE, is_owner_site

DRAFTS = {"terms_text": "terms.html", "privacy_text": "privacy.html"}
# what the drafts leave to the owner
OPEN_PLACE = re.compile(r"\[[^\[\]]+\]")


def fill_in_drafts(settings) -> None:
	for field, file in DRAFTS.items():
		if not settings.get(field):
			settings.set(
				field, Path(__file__).with_name("legal_drafts").joinpath(file).read_text(encoding="utf-8")
			)


def get_open_places(settings) -> list[str]:
	places = []
	for field in DRAFTS:
		places += OPEN_PLACE.findall(frappe.utils.strip_html(settings.get(field) or ""))
	return list(dict.fromkeys(places))


def get_legal_links() -> list[dict]:
	"""Where people read what they accept. Empty until the owner has published something."""
	settings = frappe.get_cached_doc("Owner Panel Settings")
	pages = cint(settings.show_legal_pages)
	links = []
	if settings.terms_url or pages:
		links.append({"label": _("Terms of Service"), "url": settings.terms_url or get_url("/terms")})
	if pages:
		links.append({"label": _("Privacy Policy"), "url": get_url("/privacy")})
	return links


def set_page_context(context, field: str, title: str):
	if not is_owner_site():
		raise frappe.PageDoesNotExistError
	settings = frappe.get_cached_doc("Owner Panel Settings")
	context.draft = not settings.show_legal_pages
	if not settings.get(field) or (context.draft and ROLE not in frappe.get_roles()):
		raise frappe.PageDoesNotExistError
	context.title = title
	context.text = settings.get(field)
	context.no_breadcrumbs = True
	return context
