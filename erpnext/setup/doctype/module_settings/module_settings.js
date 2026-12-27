// Copyright (c) 2026, Inovix Labs and contributors
// For license information, please see license.txt

function reload_menu() {
	// the menu is sent once, when the page loads
	frappe.show_alert({ message: __("Saved. Updating the menu…"), indicator: "green" });
	setTimeout(() => window.location.reload(), 1000);
}

async function choose_business_types() {
	const method = (name) => `erpnext.setup.business_types.${name}`;
	const { companies, types } = await frappe.xcall(method("get_companies"));
	const names = Object.keys(companies);
	const get_companies = () => Object.fromEntries(names.map((name, i) => [name, chosen(i)]));
	const chosen = (i) => dialog.get_field(`types_${i}`).get_value();

	const dialog = new frappe.ui.Dialog({
		title: __("Set by Business Type"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p class="text-muted">${__(
					"Choose what each company does. A company can have several types. All companies share one menu, so a module stays on if any of them needs it."
				)}</p>`,
			},
			...names.map((name, i) => ({
				fieldname: `types_${i}`,
				fieldtype: "MultiCheck",
				label: frappe.utils.escape_html(name),
				columns: 2,
				sort_options: false,
				options: types.map((type) => ({
					value: type.name,
					label: frappe.utils.escape_html(__(type.name)),
					description: frappe.utils.escape_html(__(type.description || "")),
					checked: companies[name].includes(type.name),
				})),
				on_change: () => show_preview(),
			})),
			{ fieldtype: "HTML", fieldname: "preview" },
		],
		primary_action_label: __("Apply"),
		async primary_action() {
			await frappe.xcall(method("apply"), { companies: get_companies() });
			dialog.hide();
			reload_menu();
		},
	});

	const show_preview = frappe.utils.debounce(async () => {
		const plan = await frappe.xcall(method("preview"), { companies: get_companies() });
		const list = (labels) => labels.map((label) => frappe.utils.escape_html(label)).join(", ");
		const lines = [];
		if (plan.switch_on.length) lines.push(__("Will be switched on: {0}", [list(plan.switch_on)]));
		if (plan.switch_off.length) lines.push(__("Will be switched off: {0}", [list(plan.switch_off)]));
		if (!lines.length) lines.push(__("The menu stays as it is."));
		if (plan.without_type.length) {
			lines.push(
				__("Nothing is switched off until every company has a type. Without one: {0}", [
					list(plan.without_type),
				])
			);
		}
		dialog.fields_dict.preview.$wrapper.html(lines.map((line) => `<p>${line}</p>`).join(""));
	}, 200);

	dialog.show();
	show_preview();
}

frappe.ui.form.on("Module Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Set by Business Type"), choose_business_types);
	},

	after_save: reload_menu,
});
