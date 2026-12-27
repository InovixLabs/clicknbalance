# import frappe
from erpnext.setup.branding import hide_external_help_items


def execute():
	# Add standard navbar items for ClickNBalance in Navbar Settings
	hide_external_help_items()
