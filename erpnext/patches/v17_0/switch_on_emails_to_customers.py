import frappe


def execute():
	# a new checkbox is off on sites that have saved their settings before
	frappe.db.set_single_value("Owner Panel Settings", "email_customers", 1)
