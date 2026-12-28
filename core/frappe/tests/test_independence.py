# Copyright (c) 2026, InovixLabs
# License: MIT. See LICENSE

"""Keeps this framework free of connections to the services of the company it comes from.

MAINTAINING.md lists what may still carry the old name, and why.
"""

import json
import re
import subprocess
from pathlib import Path

import frappe
from frappe.tests import UnitTestCase

HOSTS = re.compile(
	r"(?:https?:)?//(?:[\w-]+\.)*(?:frappe\.(?:io|cloud|school|dev)|frappecloud\.com|frappeframework\.com"
	r"|frappemail\.com|erpnext\.com)\b"
	r"|github\.com[/:]frappe/|github:frappe/|raw\.githubusercontent\.com/frappe/"
)
CODE = {
	".py",
	".js",
	".mjs",
	".cjs",
	".ts",
	".vue",
	".html",
	".json",
	".toml",
	".sh",
	".yml",
	".lock",
	".css",
}
# not run by a site
SKIPPED_FOLDERS = {
	"node_modules",
	"dist",
	"tests",
	"test",
	"patches",
	"locale",
	"playwright",
	"vitepress",
	"scripts",
}
COMMENT = re.compile(r"^\s*(?:#|//|/\*|\*|<!--)|\s(?:#|//) .*?//")

# file (from the root of the framework): what it mentions, which no program opens
ALLOWED = {
	"frappe/utils/data.py",  # examples in docstrings
	"libraries/frappe-ui/package.json",  # where the library comes from
}


class TestIndependence(UnitTestCase):
	def test_no_links_to_the_former_framework(self):
		root = Path(frappe.get_app_path("frappe")).parent
		files = subprocess.run(
			["git", "ls-files"], cwd=root, check=True, capture_output=True, text=True
		).stdout.splitlines()
		found = []
		for name in files:
			path = Path(name)
			if path.suffix not in CODE or SKIPPED_FOLDERS & set(path.parts) or name in ALLOWED:
				continue
			if path.name.startswith("test_") or ".test." in path.name or ".story." in path.name:
				continue
			for number, line in enumerate((root / path).read_text(encoding="utf-8").splitlines(), 1):
				if HOSTS.search(line) and not COMMENT.search(line):
					found.append(f"{name}:{number}: {line.strip()[:160]}")
		self.assertEqual(found, [])

	def test_add_ons_can_ask_if_usage_is_reported(self):
		# Insights imports this name in its daily job
		from frappe.utils.telemetry import is_pulse_enabled

		self.assertFalse(is_pulse_enabled())

	def test_banners_that_add_ons_import_exist(self):
		# the screens of Insights can't be built without them; they show nothing
		components = Path(frappe.get_app_path("frappe")).parent / "ui" / "src" / "components"
		for name in ("SignupBanner", "TrialBanner"):
			with self.subTest(name=name):
				self.assertTrue((components / name / "index.ts").is_file())
				self.assertIn(
					"shows nothing", (components / name / f"{name}.vue").read_text(encoding="utf-8")
				)

	def test_labels_and_descriptions_of_the_framework(self):
		name = re.compile(r"\bFrappe\b|\bERPNext\b")
		found = []
		for path in Path(frappe.get_app_path("frappe")).glob("*/doctype/*/*.json"):
			if path.stem != path.parent.name:
				continue
			doctype = json.loads(path.read_text(encoding="utf-8"))
			for row in [doctype, *(doctype.get("fields") or [])]:
				for key in ("label", "description", "documentation", "documentation_url"):
					if name.search(str(row.get(key) or "")):
						found.append(f"{path.name}: {key}: {row[key]}")
		self.assertEqual(found, [])
