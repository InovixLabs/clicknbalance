# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

"""Keeps other companies' names and support pages out of what customers see.

The framework is updated separately, so some of these tests fail on purpose when an update adds a text or a link.
Reword it in `erpnext/translations/en.csv` or in `erpnext/setup/branding.py`.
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

		response = Response(json.dumps(_get_authorization_server_metadata()), mimetype="application/json")
		branding.clean_response(response, request_to("/.well-known/oauth-authorization-server"))
		self.assertNotRegex(response.get_data(as_text=True), NAMES)
		self.assertEqual(json.loads(response.get_data())["service_documentation"], branding.SOURCE_URL)

	def test_sender_name(self):
		from frappe.email.email_body import EMail

		def sender(value):
			email = EMail(sender=value, recipients=["a@example.com"], email_account=frappe._dict(name="Test"))
			email.make()
			return str(email.msg_root["From"])

		self.assertEqual(sender("Frappe <no-reply@example.com>"), "ClickNBalance <no-reply@example.com>")
		self.assertEqual(sender("Acme Ltd <sales@example.com>"), "Acme Ltd <sales@example.com>")


class TestTexts(ERPNextTestSuite):
	def test_every_framework_text_is_reworded(self):
		with open(APP / "translations" / "en.csv", encoding="utf-8") as file:
			ours = {row[0].replace("\\n", "\n"): row[1] for row in csv.reader(file)}
		self.assertEqual([text for text in ours.values() if NAMES.search(text)], [])

		with open(frappe.get_app_path("frappe", "locale", "main.pot"), "rb") as file:
			texts = [m.id if isinstance(m.id, str) else m.id[0] for m in read_po(file) if m.id]
		self.assertEqual([text for text in texts if NAMES.search(text) and text not in ours], [])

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
		page = Response(b"<html>" + b"".join(branding.PAGE_MARKS) + b"</html>", mimetype="text/html")
		branding.clean_response(page, request_to("/login"))
		self.assertEqual(page.get_data(), b"<html></html>")

		# the marks have to be the ones in the framework's template
		template = Path(frappe.get_app_path("frappe", "templates", "base.html")).read_bytes()
		for mark in branding.PAGE_MARKS:
			self.assertIn(mark, template)

	def test_support_in_the_menu_of_the_start_screen(self):
		"""`desktop.js` finds the entry by its icon."""
		script = Path(frappe.get_app_path("frappe", "desk", "page", "desktop", "desktop.js")).read_text()
		self.assertRegex(script, r'icon: "life-buoy",\s+label: "Frappe Support"')
		names = [match[0] for match in NAMES.finditer(script.replace("frappe.cloudSettings", ""))]
		self.assertEqual(names, ["Frappe", "frappe.io"])
		page = frappe.get_doc("Page", "desktop")
		page.load_assets()
		self.assertIn("erpnext.branding.write_to_support", page.script)


class TestDeveloperTools(ERPNextTestSuite):
	def setUp(self):
		self.enterContext(patch.dict(frappe.conf, {"developer_tools": 0, "is_owner_site": 0}))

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

	def test_who_keeps_them(self):
		self.assertEqual(self.boot(), ["erpnext", "frappe"])
		with self.set_user("test@example.com"):
			for key in ("developer_tools", "is_owner_site"):
				with patch.dict(frappe.conf, {key: 1}):
					self.assertEqual(self.boot(), ["erpnext", "frappe"])
