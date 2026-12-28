# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

"""Keeps other companies' names and support pages out of what customers see.

They fail when a change, for example one taken over from ERPNext or Frappe by hand, brings such a name or link back.
Reword the text where it is written. `core/frappe/tests/test_independence.py` does the same for the framework's code.
"""

import csv
import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from babel.messages.pofile import read_po
from werkzeug.wrappers import Response

from erpnext.setup import branding, developer_tools
from erpnext.tests.utils import ERPNextTestSuite

NAMES = re.compile(
	r"\bFrappe\b|\bERPNext\b|frappectl|frappe\.(io|cloud)|frappecloud|frappeframework\.com|erpnext\.com|github\.com/frappe"
)
# visible texts of our own that name the makers on purpose
CREDITS = {"legal-notices.html"}
# names in the database, which have a label of their own
STORED_NAMES = {"Frappe CRM Allowed User"}

APP = Path(frappe.get_app_path("erpnext"))


def request_to(path: str) -> SimpleNamespace:
	return SimpleNamespace(path=path, method="GET")


class TestSettings(ERPNextTestSuite):
	def test_values_of_the_framework_are_replaced(self):
		for (doctype, field), (value, shipped) in branding.SETTINGS.items():
			for before in (None, *shipped):
				frappe.db.set_single_value(doctype, field, before)
				branding.apply_branding()
				self.assertEqual(frappe.db.get_single_value(doctype, field), value, field)

	def test_a_value_of_the_customer_stays(self):
		for doctype, field in branding.SETTINGS:
			frappe.db.set_single_value(doctype, field, "Own Value")
		branding.apply_branding()
		for doctype, field in branding.SETTINGS:
			self.assertEqual(frappe.db.get_single_value(doctype, field), "Own Value", field)

	def test_no_help_link_leads_to_the_framework(self):
		frappe.db.set_value("DocType", "ToDo", "documentation", "https://docs.frappe.io/framework/todo")
		branding.apply_branding()
		for doctype, field in (
			("DocType", "documentation"),
			("DocField", "documentation_url"),
			("Report", "documentation_url"),
		):
			links = frappe.get_all(doctype, {field: ("is", "set")}, pluck=field)
			self.assertEqual([link for link in links if branding.is_framework_link(link)], [])
		shown = frappe.get_all("Navbar Item", {"parent": "Navbar Settings", "hidden": 0}, pluck="route")
		self.assertFalse([route for route in shown if branding.is_framework_link(route)])

	def test_security_contact(self):
		settings = frappe.get_doc("Security Settings")
		settings.public_policy = None
		settings.public_contacts = []
		self.assertIn(f"mailto:{branding.SUPPORT_EMAIL}", settings.security_txt)
		self.assertIn("/security-policy", settings.security_txt)
		self.assertNotRegex(settings.security_txt, NAMES)

		settings.public_policy = "https://example.com/policy"
		settings.append("public_contacts", {"contact": "safe@example.com", "type": "Email"})
		self.assertIn("https://example.com/policy", settings.security_txt)
		self.assertIn("safe@example.com", settings.security_txt)
		self.assertNotIn(branding.SUPPORT_EMAIL, settings.security_txt)

	def test_connected_programs_do_not_see_the_framework(self):
		from frappe.integrations.oauth2 import _get_authorization_server_metadata

		metadata = _get_authorization_server_metadata()
		self.assertNotRegex(json.dumps(metadata, default=str), NAMES)
		self.assertEqual(metadata["service_documentation"], branding.SOURCE_URL)

	def test_sender_name(self):
		from frappe.email.doctype.email_account.email_account import EmailAccount

		with patch.dict(frappe.conf, {"mail_login": "no-reply@example.com", "mail_server": "localhost"}):
			frappe.conf.pop("email_sender_name", None)
			self.assertEqual(EmailAccount.get_account_details_from_site_config()["name"], "ClickNBalance")


class TestTexts(ERPNextTestSuite):
	def test_translatable_texts(self):
		with open(APP / "translations" / "en.csv", encoding="utf-8") as file:
			ours = {row[0].replace("\\n", "\n"): row[1] for row in csv.reader(file)}
		self.assertEqual([text for text in ours.values() if NAMES.search(text)], [])

		for app in ("frappe", "erpnext"):
			with open(frappe.get_app_path(app, "locale", "main.pot"), "rb") as file:
				found = []
				for message in read_po(file):
					text = message.id if isinstance(message.id, str) else message.id[0]
					in_patches = all("/patches/" in path for path, _line in message.locations)
					if (
						NAMES.search(text)
						and text not in ours
						and text not in STORED_NAMES
						and not in_patches
					):
						found.append(text)
			self.assertEqual(found, [])

	def test_our_own_texts(self):
		found = []
		translated = re.compile(r"\b_{1,2}\(\s*(\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`[^`]*`)")
		for path in [*APP.rglob("*.py"), *APP.rglob("*.js"), *APP.rglob("*.vue"), *APP.rglob("*.html")]:
			parts = path.relative_to(APP).parts
			if path.name.startswith("test_") or {"patches", "dist", "node_modules", "tests"} & set(parts):
				continue
			if path.name in CREDITS or (
				"public" in parts and {"roster", "employee_app", "banking"} & set(parts)
			):
				continue
			for text in translated.findall(path.read_text(encoding="utf-8")):
				if NAMES.search(text) and text.strip("\"'") not in ("Frappe Support",):
					found.append(f"{path.relative_to(APP)}: {text}")
		self.assertEqual(found, [])

	def test_labels_and_descriptions(self):
		found = []
		for path in APP.glob("*/doctype/*/*.json"):
			if path.stem != path.parent.name:
				continue
			doctype = json.loads(path.read_text(encoding="utf-8"))
			rows = [doctype, *(doctype.get("fields") or [])]
			for row in rows:
				for key in ("label", "description", "documentation", "documentation_url", "options"):
					text = str(row.get(key) or "")
					if NAMES.search(text) and text not in STORED_NAMES:
						found.append(f"{path.name}: {key}: {text}")
		self.assertEqual(found, [])

	def test_pages_say_nothing_about_the_framework(self):
		page = Path(frappe.get_app_path("frappe", "templates", "base.html")).read_text(encoding="utf-8")
		self.assertNotRegex(page, NAMES)
		script = Path(frappe.get_app_path("frappe", "desk", "page", "desktop", "desktop.js")).read_text()
		self.assertNotRegex(script, NAMES)


class TestDeveloperTools(ERPNextTestSuite):
	def setUp(self):
		self.enterContext(patch.dict(frappe.conf, {"developer_tools": 0, "is_owner_site": 0}))
		self.assistant = self.enterContext(patch.object(developer_tools, "is_enabled", return_value=False))

	def boot(self):
		bootinfo = frappe._dict(
			app_data=[
				{"app_name": "erpnext", "on_apps_screen": True, "module_icons": []},
				{"app_name": "frappe", "on_apps_screen": True, "module_icons": [{"title": "Studio"}]},
			]
		)
		developer_tools.add_to_boot(bootinfo)
		logo = bootinfo.app_data[1].get("app_logo_url")
		self.assertEqual(logo, branding.ICON if bootinfo.hide_developer_tools else None)
		return [app["app_name"] for app in bootinfo.app_data if app["on_apps_screen"]]

	def test_customers_do_not_see_them(self):
		with self.set_user("test@example.com"):
			self.assertEqual(self.boot(), ["erpnext"])
			blocked = frappe.get_doc("User", frappe.session.user).get_blocked_modules()
			self.assertTrue(developer_tools.MODULES <= set(blocked))
			for path in ("/studio", "/studio/app/x", "/flow"):
				with patch.object(frappe.local, "request", request_to(path), create=True):
					self.assertRaises(developer_tools.PageHidden, developer_tools.leave_hidden_page)
			with patch.object(frappe.local, "request", request_to("/desk/studio-app"), create=True):
				developer_tools.leave_hidden_page()

	def test_the_assistant_is_for_everyone_once_it_can_chat(self):
		page = b'<script src="/assets/flow_launcher.bundle.js" defer></script>'
		request = request_to("/flow")
		for ready in (False, True):
			self.assistant.return_value = ready
			with self.subTest(ready=ready), self.set_user("test@example.com"):
				bootinfo = frappe._dict(app_data=[])
				developer_tools.add_to_boot(bootinfo)
				self.assertTrue(bootinfo.hide_developer_tools)
				self.assertEqual(bool(bootinfo.hide_assistant), not ready)
				response = Response(page, mimetype="text/html")
				developer_tools.remove_launcher(response, request)
				self.assertEqual(response.get_data(), page if ready else b"")
				with patch.object(frappe.local, "request", request, create=True):
					if ready:
						developer_tools.leave_hidden_page()
					else:
						self.assertRaises(developer_tools.PageHidden, developer_tools.leave_hidden_page)
				with patch.object(frappe.local, "request", request_to("/studio"), create=True):
					self.assertRaises(developer_tools.PageHidden, developer_tools.leave_hidden_page)

	def test_who_keeps_them(self):
		self.assertEqual(self.boot(), ["erpnext", "frappe"])
		with self.set_user("test@example.com"):
			for key in ("developer_tools", "is_owner_site"):
				with patch.dict(frappe.conf, {key: 1}):
					self.assertEqual(self.boot(), ["erpnext", "frappe"])
