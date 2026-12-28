# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

"""Keeps the framework's tools for developers, Studio, Flow and the Framework icon, out of customers' sight.

Administrator always has them, and so does everyone who has them on the owner's site. `developer_tools` in the
`site_config.json` of a site shows them to its other users too, as far as their roles allow:

	bench --site <site> set-config -p developer_tools 1

The assistant is one of Flow's screens, but not only for developers: once a site has an AI service with a model, its
panel and its page are there for everyone whose role allows it (Flow User or System Manager).

This hides screens. It changes no permission.
"""

import re

import frappe
from frappe.flow.lib.model import is_enabled
from frappe.utils import cint
from werkzeug.exceptions import HTTPException
from werkzeug.utils import redirect

from erpnext.owner_panel.access import is_owner_site
from erpnext.setup.branding import ICON

MODULES = {"Flow", "Studio"}
ASSISTANT_PAGE = "flow"
PAGES = {ASSISTANT_PAGE, "studio"}
LAUNCHER = re.compile(rb'<script src="[^"]*flow_launcher[^"]*"[^>]*></script>')


def can_see_developer_tools() -> bool:
	return (
		frappe.session.user == "Administrator"
		or is_owner_site()
		or cint(frappe.conf.get("developer_tools")) == 1
	)


def can_see_assistant() -> bool:
	return can_see_developer_tools() or is_enabled()


class PageHidden(HTTPException):
	code = 302


def leave_hidden_page() -> None:
	"""Send people who open Studio or Flow by its address to the start screen (`before_request` hook)."""
	request = frappe.request
	page = request.path.strip("/").split("/")[0]
	if request.method not in ("GET", "HEAD") or page not in PAGES:
		return
	if not (can_see_assistant() if page == ASSISTANT_PAGE else can_see_developer_tools()):
		raise PageHidden(response=redirect("/desk"))


def remove_launcher(response, request) -> None:
	"""Take the button of the assistant off the page (`after_request` hook)."""
	if not response or response.direct_passthrough or response.mimetype != "text/html":
		return
	data = response.get_data()
	if b"flow_launcher" in data and not can_see_assistant():
		response.set_data(LAUNCHER.sub(b"", data))


def add_to_boot(bootinfo) -> None:
	if not can_see_assistant():
		bootinfo.hide_assistant = 1
	if can_see_developer_tools():
		return
	bootinfo.hide_developer_tools = 1
	for app in bootinfo.get("app_data") or []:
		if app["app_name"] == "frappe":
			app["on_apps_screen"] = False
			app["module_icons"] = []
			# shown next to the menu of the general settings
			app["app_logo_url"] = ICON
