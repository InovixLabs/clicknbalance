// Copyright (c) 2026, Inovix Labs and contributors
// For license information, please see license.txt

frappe.listview_settings["Customer Site"] = {
	add_fields: ["status", "trial_ends_on"],
	has_indicator_for_draft: 1,
	hide_name_column: true,
	get_indicator(doc) {
		const color = {
			"Waiting for Email": "gray",
			Creating: "blue",
			Trial: "orange",
			Active: "green",
			Suspended: "red",
			Failed: "red",
			Removed: "gray",
		}[doc.status];
		return [__(doc.status), color, `status,=,${doc.status}`];
	},
};
