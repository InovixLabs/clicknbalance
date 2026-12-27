# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from erpnext.owner_panel import provisioning
from erpnext.owner_panel.access import ensure_owner_site
from erpnext.owner_panel.limits import validate_modules


class SitePlan(Document):
	"""What customers pay for: the users, companies and modules they may use."""

	def validate(self):
		ensure_owner_site()
		validate_modules(self)

	def on_update(self):
		if self.is_new():
			return
		provisioning.apply_plans_later(
			frappe.get_all(
				"Customer Site", {"plan": self.name, "status": ("in", provisioning.WITH_SITE)}, pluck="name"
			)
		)
