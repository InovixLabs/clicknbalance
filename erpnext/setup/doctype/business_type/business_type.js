// Copyright (c) 2026, Inovix Labs and contributors
// For license information, please see license.txt

frappe.ui.form.on("Business Type", {
	refresh(frm) {
		frm.set_intro(
			__(
				"Tick the modules this kind of business needs. To update the menu afterwards, open Module Settings and choose Set by Business Type."
			)
		);
		if (!frm.is_new() && frappe.model.can_write("Module Settings")) {
			frm.add_custom_button(__("Module Settings"), () => frappe.set_route("Form", "Module Settings"));
		}
	},
});
