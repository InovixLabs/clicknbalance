// Copyright (c) 2026, InovixLabs
// For license information, please see license.txt

frappe.listview_settings["Company"] = {
	onload() {
		// a list of one is of no use to the people of a company
		const access = frappe.boot.company_access;
		if (access?.limited && access.companies.length === 1) {
			frappe.set_re_route("Form", "Company", access.companies[0]);
		}
	},
};
