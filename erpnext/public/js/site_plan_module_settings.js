// On a customer's site, the modules that the plan leaves out cannot be switched on, so their switches are not
// shown (`erpnext/setup/site_plan.py`).
frappe.ui.form.on("Module Settings", {
	refresh(frm) {
		const switches = frappe.boot.site_plan?.switches_not_in_plan || [];
		if (!switches.length) return;

		switches.forEach((name) => frm.set_df_property(name, "hidden", 1));
		const labels = switches.map((name) => __(frappe.meta.get_label(frm.doctype, name)));
		frm.set_intro(__("Not included in your plan: {0}.", [labels.join(", ")]), "blue");
	},
});
