// Copyright (c) 2026, Inovix Labs and contributors
// For license information, please see license.txt

frappe.listview_settings["Approval Rule"] = {
	add_fields: ["enabled"],

	get_indicator(doc) {
		return doc.enabled ? [__("On"), "green", "enabled,=,1"] : [__("Off"), "gray", "enabled,=,0"];
	},
};
