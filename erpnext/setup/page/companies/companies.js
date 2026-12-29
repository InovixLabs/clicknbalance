// Copyright (c) 2026, InovixLabs
// For license information, please see license.txt

frappe.pages["companies"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Companies"), single_column: true });
	wrapper.companies = new Companies(page);
};

frappe.pages["companies"].on_page_show = (wrapper) => wrapper.companies.refresh();

const API = "erpnext.setup.page.companies.companies.";
const esc = frappe.utils.escape_html;
const FIGURES = [
	["sales", __("Sales This Year")],
	["receivable", __("To Receive")],
	["payable", __("To Pay")],
	["money", __("Bank and Cash")],
];

class Companies {
	constructor(page) {
		this.page = page;
		this.$body = $(`<div class="companies" style="padding: var(--padding-md);"></div>`).appendTo(page.main);
		page.set_primary_action(__("Add Company"), () => this.add(), "plus");
		page.add_inner_button(__("People"), () => frappe.set_route("my-staff"));
		this.$body.on("click", "[data-action]", (e) => {
			e.preventDefault();
			const { action, company } = e.currentTarget.dataset;
			this[action](this.companies.find((row) => row.name === company));
		});
	}

	async refresh() {
		const { message } = await frappe.call(API + "get_overview");
		Object.assign(this, message);
		this.render();
	}

	render() {
		if (!this.companies.length) {
			this.$body.html(`<p class="text-muted">${__("No companies yet. Add the first one.")}</p>`);
			return;
		}
		this.$body.html(`
			${this.notice()}
			${this.totals()}
			<div class="table-responsive"><table class="table">
				<thead><tr>
					<th>${__("Company")}</th><th>${__("Owner")}</th>
					${FIGURES.map(([, label]) => `<th class="text-right">${label}</th>`).join("")}
					<th class="text-right">${__("People")}</th><th>${__("Last Seen")}</th><th></th>
				</tr></thead>
				<tbody>${this.companies.map((company) => this.row(company)).join("")}</tbody>
			</table></div>`);
	}

	notice() {
		const notices = [
			[
				this.unassigned,
				"These people cannot sign in, because they are not connected to a company: {0}. Give each of them a User Permission for their company.",
			],
			[
				this.unsafe,
				"These people are limited to a company, but they are System Managers, who can lift the limit: {0}. Give them the role profile Company Owner instead.",
			],
		];
		return notices
			.filter(([people]) => people.length)
			.map(
				([people, text]) =>
					`<div class="alert alert-warning">${__(text, [people.map(esc).join(", ")])}</div>`
			)
			.join("");
	}

	// companies with different currencies can't be added up
	totals() {
		const currencies = new Set(this.companies.map((row) => row.default_currency));
		if (this.companies.length < 2 || currencies.size > 1) return "";
		const [currency] = currencies;
		const cards = FIGURES.map(([field, label]) => {
			const sum = this.companies.reduce((total, row) => total + row[field], 0);
			return `<div class="frappe-card" style="flex: 1 1 180px; padding: var(--padding-md);">
				<div class="text-muted small">${label}</div>
				<div style="font-size: var(--text-xl); font-weight: 600;">${format_currency(sum, currency, 0)}</div>
			</div>`;
		}).join("");
		return `<div class="text-muted small" style="margin-bottom: var(--margin-sm);">${__("All companies together")}</div>
			<div style="display: flex; flex-wrap: wrap; gap: var(--margin-md); margin-bottom: var(--margin-lg);">${cards}</div>`;
	}

	row(company) {
		const name = esc(company.name);
		const button = (action, label, look = "btn-default") =>
			`<button class="btn ${look} btn-xs" data-action="${action}" data-company="${name}">${label}</button>`;
		const owners = company.owners
			.map((owner) => `<div title="${esc(owner.email)}">${esc(owner.full_name)}</div>`)
			.join("");
		return `<tr${company.suspended ? ` class="text-muted"` : ""}>
			<td>
				<a href="#" data-action="open" data-company="${name}"><b>${name}</b></a>
				${
					company.suspended
						? `<span class="indicator-pill red" title="${esc(company.suspended_because || "")}">${__(
								"Suspended"
						  )}</span>`
						: ""
				}
				<div class="text-muted small">${esc(company.country || "")}</div>
			</td>
			<td>${owners || button("add_owner", __("Add Owner"))}</td>
			${FIGURES.map(
				([field]) =>
					`<td class="text-right">${format_currency(company[field], company.default_currency, 0)}</td>`
			).join("")}
			<td class="text-right">${company.users}</td>
			<td>${company.last_active ? comment_when(company.last_active) : `<span class="text-muted">${__("Never")}</span>`}</td>
			<td class="text-right" style="white-space: nowrap;">
				${button("open", __("Open"), "btn-primary")}
				${button("edit", __("Details"))}
				${company.suspended ? button("reactivate", __("Reactivate")) : button("suspend", __("Suspend"))}
			</td>
		</tr>`;
	}

	open(company) {
		erpnext.switch_company(company.name);
	}

	edit(company) {
		frappe.set_route("Form", "Company", company.name);
	}

	add() {
		const last = this.companies[0] || {};
		const dialog = new frappe.ui.Dialog({
			title: __("Add Company"),
			fields: [
				{ fieldname: "company_name", fieldtype: "Data", label: __("Name"), reqd: 1 },
				{
					fieldname: "abbr",
					fieldtype: "Data",
					label: __("Abbreviation"),
					reqd: 1,
					length: 10,
					description: __("Ends the name of every account. It cannot be changed later."),
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "country",
					fieldtype: "Link",
					options: "Country",
					label: __("Country"),
					reqd: 1,
					default: last.country || frappe.sys_defaults.country,
				},
				{
					fieldname: "currency",
					fieldtype: "Link",
					options: "Currency",
					label: __("Currency"),
					reqd: 1,
					default: last.default_currency || frappe.sys_defaults.currency,
				},
				{ fieldtype: "Section Break" },
				{
					fieldname: "business_types",
					fieldtype: "MultiSelectPills",
					label: __("Business Types"),
					get_data: (txt) => frappe.db.get_link_options("Business Type", txt),
				},
				{ fieldtype: "Section Break", label: __("Owner") },
				...this.owner_fields(false),
			],
			primary_action_label: __("Add"),
			primary_action: async (values) => {
				const { message } = await frappe.call({
					method: API + "add_company",
					args: values,
					btn: dialog.get_primary_btn(),
					freeze: true,
					freeze_message: __("Setting up the accounts of the company"),
				});
				dialog.hide();
				await this.refresh();
				if (message.owner) erpnext.show_password_link(message.owner, values.owner_name);
			},
		});
		dialog.fields_dict.company_name.$input.on("change", () => {
			if (dialog.get_value("abbr")) return;
			const words = dialog.get_value("company_name").split(/\s+/).filter(Boolean);
			dialog.set_value("abbr", words.map((word) => word[0]).join("").toUpperCase().slice(0, 10));
		});
		dialog.show();
	}

	owner_fields(reqd) {
		return [
			{ fieldname: "owner_name", fieldtype: "Data", label: __("Name of the Owner"), reqd },
			{ fieldname: "owner_email", fieldtype: "Data", options: "Email", label: __("Email of the Owner"), reqd },
			{
				fieldname: "send_email",
				fieldtype: "Check",
				label: __("Email them the link to choose a password"),
				default: 1,
			},
		];
	}

	add_owner(company) {
		const dialog = new frappe.ui.Dialog({
			title: __("Add the Owner of {0}", [esc(company.name)]),
			fields: this.owner_fields(true),
			primary_action_label: __("Add"),
			primary_action: async (values) => {
				const { message } = await frappe.call({
					method: "erpnext.setup.company_people.add_person",
					args: {
						email: values.owner_email,
						full_name: values.owner_name,
						profile: "Company Owner",
						companies: [company.name],
						send_email: values.send_email,
					},
					btn: dialog.get_primary_btn(),
				});
				dialog.hide();
				await this.refresh();
				erpnext.show_password_link(message, values.owner_name);
			},
		});
		dialog.show();
	}

	suspend(company) {
		frappe.prompt(
			{
				fieldname: "reason",
				fieldtype: "Small Text",
				label: __("Reason"),
				description: __("Shown to its people when they sign in. Nothing is deleted."),
			},
			async ({ reason }) => {
				await frappe.xcall(API + "suspend_company", { company: company.name, reason });
				this.refresh();
			},
			__("Suspend {0}", [esc(company.name)]),
			__("Suspend")
		);
	}

	async reactivate(company) {
		await frappe.xcall(API + "reactivate_company", { company: company.name });
		this.refresh();
	}
}
