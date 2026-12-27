import frappe

from erpnext.setup.approvals import create_ready_made_rules
from erpnext.setup.business_types import create_ready_made_types


def execute():
	"""Nothing changes for the users: no company gets a type, and every approval rule starts switched off."""
	create_ready_made_types()
	for company in frappe.get_all("Company", pluck="name"):
		create_ready_made_rules(company)
