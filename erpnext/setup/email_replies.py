# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

"""Who gets the answer when someone replies to an email that nobody in particular has sent.

An email that a user sends is answered by that user, and an email account that the customer has set up is answered
by its owner. What is left are the emails from the server's own mailbox, which nobody reads:

- about an account, such as a new password: our support
- all others, such as reminders and statements: the company that uses the site, never us
"""

from email.utils import getaddresses

import frappe

from erpnext.setup.site_plan import get_support_email

# from the framework's template for emails about an account
ACCOUNT_EMAIL = b"auth-email"


def set_reply_address(email) -> None:
	"""`make_email_body_message` hook."""
	# names the framework, and nothing reads it
	del email.msg_root["X-Frappe-Site"]

	account = email.email_account
	if not account.get("from_site_config") or not account.get("email_id"):
		return
	replies_to = [address.lower() for _name, address in getaddresses([str(email.msg_root["Reply-To"] or "")])]
	if any(address and address != account.email_id.lower() for address in replies_to):
		return

	if address := get_support_email() if is_account_email(email) else get_company_email():
		email.set_header("Reply-To", address)


def is_account_email(email) -> bool:
	for part in email.msg_root.walk():
		if part.get_content_type() == "text/html":
			return ACCOUNT_EMAIL in part.get_payload(decode=True)
	return False


def get_company_email() -> str | None:
	company = frappe.db.get_single_value("Global Defaults", "default_company")
	return company and frappe.get_cached_value("Company", company, "email")
