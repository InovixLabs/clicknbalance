# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

import os
import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, getdate, today
from frappe.utils.password import get_decrypted_password, remove_encrypted_password, set_encrypted_password

from erpnext.owner_panel import customer_emails, provisioning
from erpnext.owner_panel.access import ensure_owner_site
from erpnext.owner_panel.limits import validate_modules

# a name that works as one part of an internet address
WEB_ADDRESS = re.compile(r"[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])")


class CustomerSite(Document):
	"""An organization that uses ClickNBalance on a site of its own."""

	def before_insert(self):
		ensure_owner_site()
		self.web_address = (self.web_address or "").strip().lower()
		self.email = (self.email or "").strip().lower()
		validate_web_address(self.web_address)
		settings = frappe.get_cached_doc("Owner Panel Settings")
		self.site_name = f"{self.web_address}.{settings.base_domain}"
		self.site_url = get_site_url(self.site_name, settings)
		self.signup_key = frappe.generate_hash(length=40)
		self.status = "Creating"
		if self.flags.from_signup and settings.verify_email:
			self.status = "Waiting for Email"
			self.email_key = frappe.generate_hash(length=40)

	def validate(self):
		ensure_owner_site()
		if self.own_limits:
			validate_modules(self)

	def after_insert(self):
		if self.status == "Waiting for Email":
			customer_emails.send_confirmation(self)
		else:
			provisioning.start_creation(self.name)

	def on_update(self):
		if not self.is_new() and self.status in provisioning.WITH_SITE:
			provisioning.apply_plans_later([self.name])

	def on_trash(self):
		if self.status in (*provisioning.WITH_SITE, "Creating"):
			frappe.throw(_("This customer still has a site. Use Remove Site first."))

	def confirm_email(self):
		if self.status == "Waiting for Email":
			self.db_set({"status": "Creating", "email_key": None})
			provisioning.start_creation(self.name)

	def keep_handover_password(self, password: str):
		set_encrypted_password(self.doctype, self.name, password, "handover_password")
		self.db_set("handover_password", "*" * 10)

	def set_status(self, status: str, reason: str | None = None):
		self.status = status
		self.status_reason = reason
		self.save()

	@frappe.whitelist()
	def suspend(self, reason: str | None = None):
		self.check_status("Trial", "Active")
		self.set_status("Suspended", reason)
		customer_emails.send_suspended(self)

	def end_trial(self):
		self.check_status("Trial")
		self.set_status("Suspended", _(provisioning.TRIAL_ENDED))
		customer_emails.send_trial_ended(self)

	@frappe.whitelist()
	def reactivate(self, trial_ends_on: str | None = None):
		"""Let the customer in again, as a paying customer or until the end of a trial."""
		self.check_status("Suspended", "Trial")
		if trial_ends_on and getdate(trial_ends_on) < getdate(today()):
			frappe.throw(_("Choose today or a later day."))
		was_suspended = self.status == "Suspended"
		self.trial_ends_on = trial_ends_on
		self.set_status("Trial" if trial_ends_on else "Active")
		if was_suspended:
			customer_emails.send_open_again(self)
		elif self.status == "Active":
			customer_emails.send_trial_became_active(self)

	@frappe.whitelist()
	def try_again(self):
		self.check_status("Failed")
		self.error = None
		self.set_status("Creating")
		provisioning.start_creation(self.name)

	@frappe.whitelist()
	def remove_site(self, web_address: str):
		"""Back the site up and delete it. The record stays until it is deleted too."""
		self.check_status(*provisioning.WITH_SITE)
		if web_address != self.web_address:
			frappe.throw(_("The address does not match."))
		for field in ("password", "handover_password"):
			remove_encrypted_password(self.doctype, self.name, field)
		self.handover_password = None
		self.set_status("Removed")
		frappe.enqueue(
			provisioning.remove_customer_site, customer=self.name, queue="long", enqueue_after_commit=True
		)

	@frappe.whitelist()
	def check_usage(self):
		self.check_permission("read")
		provisioning.check_usage([self.name])

	@frappe.whitelist()
	def show_password(self) -> str | None:
		"""The password that was made for the first administrator. It is deleted once it has been shown."""
		self.check_permission("write")
		password = get_decrypted_password(self.doctype, self.name, "handover_password", raise_exception=False)
		remove_encrypted_password(self.doctype, self.name, "handover_password")
		self.db_set("handover_password", None)
		return password

	def check_status(self, *allowed):
		self.check_permission("write")
		if self.status not in allowed:
			frappe.throw(_("This cannot be done while the status is {0}.").format(_(self.status)))


def validate_web_address(web_address: str) -> None:
	settings = frappe.get_cached_doc("Owner Panel Settings")
	if not settings.base_domain:
		frappe.throw(_("Set the main domain in Owner Panel Settings first."))
	if not WEB_ADDRESS.fullmatch(web_address or ""):
		frappe.throw(_("Use 3 to 40 small letters, numbers and hyphens for the address."))

	reserved = (settings.reserved_addresses or "").lower().split()
	site_name = f"{web_address}.{settings.base_domain}"
	if (
		web_address in reserved
		or frappe.db.exists("Customer Site", web_address)
		or os.path.exists(os.path.join(frappe.local.sites_path, site_name))
	):
		frappe.throw(_("The address {0} is taken. Please choose another.").format(frappe.bold(web_address)))


def get_site_url(site_name: str, settings) -> str:
	scheme = "https" if settings.use_https else "http"
	port = f":{cint(settings.port)}" if cint(settings.port) else ""
	return f"{scheme}://{site_name}{port}"
