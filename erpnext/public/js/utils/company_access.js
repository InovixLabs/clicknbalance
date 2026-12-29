// Copyright (c) 2026, InovixLabs
// For license information, please see license.txt

// The company someone works in: its name above the menu, and the way to another one for people who have several.
// `erpnext/setup/company_access.py` sends who may see what.
frappe.provide("erpnext");

erpnext.switch_company = async function (company) {
	await frappe.xcall("erpnext.setup.page.companies.companies.open_company", { company });
	// every screen has read the company of before
	window.location.href = "/desk/home";
};

erpnext.show_password_link = function ({ link }, name) {
	const who = frappe.utils.escape_html(name);
	if (!link) {
		frappe.show_alert({ message: __("{0} gets an email with a link to choose a password.", [who]), indicator: "green" });
		return;
	}
	const dialog = new frappe.ui.Dialog({
		title: __("Password Link"),
		fields: [
			{ fieldtype: "HTML", options: `<p>${__("Give this link to {0}. It opens a page to choose a password.", [who])}</p>` },
			{ fieldname: "link", fieldtype: "Small Text", read_only: 0, default: link },
		],
		primary_action_label: __("Copy"),
		primary_action: () => {
			frappe.utils.copy_to_clipboard(link);
			dialog.hide();
		},
	});
	dialog.show();
};

function choose_company(companies, current) {
	const dialog = new frappe.ui.Dialog({
		title: __("Choose a Company"),
		fields: [
			{
				fieldname: "company",
				fieldtype: "Autocomplete",
				label: __("Company"),
				options: companies,
				default: current,
				reqd: 1,
			},
		],
		primary_action_label: __("Open"),
		primary_action: ({ company }) => erpnext.switch_company(company),
	});
	dialog.show();
}

function show_company() {
	const access = frappe.boot.company_access;
	const $sidebar = $(".body-sidebar .body-sidebar-top");
	if (!access?.companies.length || !$sidebar.length || $(".current-company").length) return;

	const current = frappe.defaults.get_user_default("Company") || access.companies[0];
	const several = access.companies.length > 1;
	const $button = $(`<button class="btn-reset current-company" type="button">
		<span class="ellipsis"></span>${several ? frappe.utils.icon("chevrons-up-down", "xs") : ""}
	</button>`).css({
		display: "flex",
		"align-items": "center",
		"justify-content": "space-between",
		width: "100%",
		padding: "6px 8px",
		"font-size": "var(--text-sm)",
		"font-weight": 500,
		cursor: several ? "pointer" : "default",
	});
	$button.find("span").text(current);
	$button.attr("title", several ? __("Change the company you work in") : __("Your company"));
	if (several) $button.on("click", () => choose_company(access.companies, current));
	$sidebar.before($button);
}

$(document).on("app_ready", show_company);
