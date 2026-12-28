# Copyright (c) 2026, InovixLabs
# License: MIT. See LICENSE

import json
from unittest.mock import patch

import frappe
from frappe.app import handle_exception
from frappe.tests import IntegrationTestCase
from frappe.utils.response import is_full_traceback_allowed


class TestErrorDetails(IntegrationTestCase):
	def setUp(self):
		self.enterContext(patch.dict(frappe.conf, {"developer_mode": 0, "developer_tools": 0}))
		self.enterContext(patch.object(frappe, "_dev_server", 0))
		self.enterContext(self.change_settings("System Settings", allow_error_traceback=1))

	def error_of(self, path="/api/method/x", headers=None, exc=frappe.ValidationError):
		from werkzeug.test import EnvironBuilder
		from werkzeug.wrappers import Request

		request = Request(EnvironBuilder(path=path, headers=headers or {}).get_environ())
		with (
			patch.object(frappe.local, "request", request, create=True),
			patch.object(frappe.local, "error_log", []),
			patch.object(frappe.local, "message_log", []),
			patch.object(frappe.local, "response", frappe._dict(docs=[])),
			patch.object(frappe.local, "is_ajax", True, create=True),
		):
			try:
				raise exc("Choose an account")
			except exc as e:
				return json.loads(handle_exception(e).data)

	def test_people_get_the_message_without_files_of_the_server(self):
		with self.set_user("test@example.com"):
			for exc in (frappe.ValidationError, ZeroDivisionError):
				error = self.error_of(exc=exc)
				self.assertEqual(error["exc_type"], exc.__name__)
				self.assertEqual(error["exception"], f"{exc.__name__}: Choose an account")
				self.assertEqual(json.loads(error["exc"]), [error["exception"]])
				self.assertNotIn("_exc_source", error)

				error = self.error_of("/api/v2/method/x", exc=exc)["errors"][0]
				self.assertEqual(error["exception"], f"{exc.__name__}: Choose an account")

	def test_who_gets_the_full_text(self):
		self.assertIn("Traceback", self.error_of()["exc"])
		with self.set_user("test@example.com"):
			self.assertIn("Traceback", self.error_of(headers={"Authorization": "token a:b"})["exc"])
			for key in ("developer_mode", "developer_tools"):
				with patch.dict(frappe.conf, {key: 1}):
					self.assertTrue(is_full_traceback_allowed())

	def test_nobody_gets_it_when_the_setting_is_off(self):
		with self.change_settings("System Settings", allow_error_traceback=0):
			self.assertNotIn("exc", self.error_of())
