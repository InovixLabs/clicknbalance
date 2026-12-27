# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document

from erpnext.owner_panel import provisioning
from erpnext.owner_panel.access import ensure_owner_site

DOMAIN = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*")


class OwnerPanelSettings(Document):
	def validate(self):
		ensure_owner_site()
		self.base_domain = (self.base_domain or "").strip().strip(".").lower()
		if not DOMAIN.fullmatch(self.base_domain):
			frappe.throw(_("Write the main domain like example.com, without http:// or a port."))
		if self.verify_email and not provisioning.can_send_email():
			frappe.throw(_("Set up an outgoing email account first, or people cannot confirm their address."))

	def on_update(self):
		# customers see these on their sites
		if self.has_value_changed("support_contact") or self.has_value_changed("trial_notice_days"):
			provisioning.apply_plans_later(
				frappe.get_all(
					"Customer Site", {"status": ("in", provisioning.WITH_SITE)}, pluck="name"
				)
			)
