// Copyright (c) 2026, Inovix Labs and contributors
// For license information, please see license.txt

frappe.ui.form.on("Approval Rule", {
	setup(frm) {
		frm.set_query("document_type", () => ({ query: "erpnext.setup.approvals.document_type_query" }));
		frm.set_query("role", "steps", () => ({
			filters: { name: ["in", frm.approver_roles || []] },
		}));
	},

	refresh(frm) {
		frm.trigger("load_options");
	},

	document_type(frm) {
		frm.set_value("amount_field", "");
		frm.clear_table("conditions");
		frm.refresh_field("conditions");
		frm.trigger("load_options");
	},

	async load_options(frm) {
		const document_type = frm.doc.document_type;
		if (!document_type) return;

		const options = await frappe.xcall("erpnext.setup.approvals.get_document_options", {
			document_type,
		});
		if (frm.doc.document_type !== document_type) return;

		frm.approver_roles = options.roles;
		frm.set_df_property("amount_field", "options", [{ value: "", label: "" }, ...options.amount_fields]);
		frm.fields_dict.conditions.grid.update_docfield_property("field", "options", [
			{ value: "", label: "" },
			...options.fields,
		]);
		if (frm.is_new() && !frm.doc.amount_field && options.default_amount_field) {
			frm.set_value("amount_field", options.default_amount_field);
		}
	},
});
