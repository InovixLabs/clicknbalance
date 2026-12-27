# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

from unittest.mock import patch

import frappe
from frappe.email.doctype.email_account.email_account import EmailAccount
from frappe.email.email_body import get_email

from erpnext.setup.branding import SUPPORT_EMAIL
from erpnext.tests.utils import ERPNextTestSuite

MAILBOX = "notifications@example.com"


class TestEmailReplies(ERPNextTestSuite):
	def setUp(self):
		frappe.db.set_single_value("Global Defaults", "default_company", "_Test Company")
		frappe.db.set_value("Company", "_Test Company", "email", "office@example.com")
		frappe.clear_document_cache("Company", "_Test Company")

	def get_reply_address(self, about_account=False, shared=True, **values):
		with patch.dict(frappe.conf, {"mail_server": "localhost", "auto_email_id": MAILBOX}):
			account = EmailAccount.find_from_config()
		if not shared:
			account.from_site_config = 0
		html = '<table class="body-table auth-email"></table>' if about_account else "<p>Hello</p>"
		email = get_email(["a@example.com"], content=html, formatted=html, email_account=account, **values)
		email.make()
		self.assertNotIn("X-Frappe-Site", email.msg_root)
		return str(email.msg_root["Reply-To"])

	def test_a_person_gets_the_reply(self):
		reply = self.get_reply_address(sender=MAILBOX, reply_to="ann@example.com")
		self.assertEqual(reply, "ann@example.com")

	def test_the_company_gets_replies_to_business_emails(self):
		self.assertEqual(self.get_reply_address(sender=MAILBOX, reply_to=MAILBOX), "office@example.com")

	def test_support_gets_replies_to_emails_about_accounts(self):
		reply = self.get_reply_address(about_account=True, sender=MAILBOX, reply_to=MAILBOX)
		self.assertEqual(reply, SUPPORT_EMAIL)
		with patch.dict(frappe.conf, {"site_plan": {"support_contact": "Call 0171 or help@example.net"}}):
			reply = self.get_reply_address(about_account=True, sender=MAILBOX, reply_to=MAILBOX)
		self.assertEqual(reply, "help@example.net")

	def test_an_account_of_the_customer_is_left_alone(self):
		reply = self.get_reply_address(about_account=True, shared=False, sender=MAILBOX, reply_to=MAILBOX)
		self.assertEqual(reply, MAILBOX)

	def test_the_framework_marks_emails_about_accounts(self):
		"""`set_reply_address` finds them by the class in this template."""
		template = frappe.read_file(frappe.get_app_path("frappe", "templates", "emails", "auth_email.html"))
		self.assertIn('class="body-table auth-email"', template)
