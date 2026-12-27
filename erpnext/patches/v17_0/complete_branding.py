import frappe

from erpnext.owner_panel.access import is_owner_site
from erpnext.owner_panel.setup import set_support_contact
from erpnext.setup.branding import OLD_VIDEOS, turn_off_update_popup


def execute():
	"""The names, logo and links are set after every update (`apply_branding`). This is what is done once."""
	turn_off_update_popup()

	frappe.db.set_value(
		"Onboarding Step",
		{"intro_video_url": ("in", OLD_VIDEOS)},
		"intro_video_url",
		None,
		update_modified=False,
	)
	frappe.db.set_value(
		"Custom Field",
		{"fieldname": "crm_deal", "label": "Frappe CRM Deal"},
		"label",
		"External CRM Deal",
		update_modified=False,
	)
	if is_owner_site():
		set_support_contact()
