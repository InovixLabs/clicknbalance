// Copyright (c) 2026, InovixLabs
// For license information, please see license.txt

frappe.pages["my-staff"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("My Staff"), single_column: true });
	wrapper.my_staff = new MyStaff(page);
};

frappe.pages["my-staff"].on_page_show = (wrapper) => wrapper.my_staff.refresh();

const API = "erpnext.setup.company_people.";
const esc = frappe.utils.escape_html;

class MyStaff {
	constructor(page) {
		this.page = page;
		this.$body = $(`<div class="my-staff" style="padding: var(--padding-md);"></div>`).appendTo(page.main);
		page.set_primary_action(__("Add Person"), () => this.add(), "plus");
		this.$body.on("click", "[data-action]", (e) => {
			const { action, user } = e.currentTarget.dataset;
			this[action](this.people.find((person) => person.name === user));
		});
	}

	async refresh() {
		const { message } = await frappe.call(API + "get_staff");
		Object.assign(this, message);
		this.administrator = frappe.boot.company_access?.administrator;
		this.render();
	}

	render() {
		if (!this.people.length) {
			this.$body.html(
				`<p class="text-muted">${__(
					"Nobody yet. Add the people who work for you, and choose what each of them does."
				)}</p>`
			);
			return;
		}
		const several = this.companies.length > 1;
		const rows = this.people.map((person) => this.row(person, several)).join("");
		this.$body.html(`
			<div class="table-responsive"><table class="table">
				<thead><tr>
					<th>${__("Name")}</th><th>${__("Work")}</th>
					${several ? `<th>${__("Company")}</th>` : ""}
					<th>${__("Login")}</th><th>${__("Last Seen")}</th><th></th>
				</tr></thead>
				<tbody>${rows}</tbody>
			</table></div>`);
	}

	row(person, several) {
		const buttons = [];
		const button = (action, label) =>
			buttons.push(
				`<button class="btn btn-default btn-xs" data-action="${action}" data-user="${esc(
					person.name
				)}">${label}</button>`
			);
		if (person.name !== this.me && (!person.is_owner || this.administrator)) {
			button("change", __("Change"));
			if (person.enabled) button("password", __("Password Link"));
			button("toggle", person.enabled ? __("Switch Off") : __("Switch On"));
		}
		const work = person.profiles.map((name) => esc(__(name))).join(", ") || __("Custom roles");
		return `<tr>
			<td><b>${esc(person.full_name)}</b><br><span class="text-muted small">${esc(person.email)}</span></td>
			<td>${work}</td>
			${several ? `<td>${person.companies.map(esc).join("<br>")}</td>` : ""}
			<td><span class="indicator-pill ${person.enabled ? "green" : "gray"}">${
				person.enabled ? __("On") : __("Off")
			}</span></td>
			<td>${person.last_active ? comment_when(person.last_active) : `<span class="text-muted">${__("Never")}</span>`}</td>
			<td class="text-right" style="white-space: nowrap;">${buttons.join(" ")}</td>
		</tr>`;
	}

	fields(person) {
		const fields = [
			{
				fieldname: "profile",
				fieldtype: "Select",
				label: __("What They Do"),
				options: this.profiles.map((name) => ({ value: name, label: __(name) })),
				default: person?.profiles[0],
				reqd: 1,
				description: __("Decides what they see and may change. A company owner sees everything of the company."),
			},
		];
		if (this.companies.length > 1) {
			fields.push({
				fieldname: "companies",
				fieldtype: "MultiSelectPills",
				label: __("Companies"),
				default: person?.companies,
				reqd: 1,
				get_data: () => this.companies,
			});
		}
		return fields;
	}

	add() {
		const dialog = new frappe.ui.Dialog({
			title: __("Add Person"),
			fields: [
				{ fieldname: "full_name", fieldtype: "Data", label: __("Name"), reqd: 1 },
				{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("Email"), reqd: 1 },
				...this.fields(),
				{
					fieldname: "send_email",
					fieldtype: "Check",
					label: __("Email them the link to choose a password"),
					default: 1,
				},
			],
			primary_action_label: __("Add"),
			primary_action: async (values) => {
				const { message } = await frappe.call({
					method: API + "add_person",
					args: values,
					btn: dialog.get_primary_btn(),
				});
				dialog.hide();
				await this.refresh();
				erpnext.show_password_link(message, values.full_name);
			},
		});
		dialog.show();
	}

	change(person) {
		const dialog = new frappe.ui.Dialog({
			title: __("Change {0}", [esc(person.full_name)]),
			fields: this.fields(person),
			primary_action_label: __("Save"),
			primary_action: async (values) => {
				await frappe.call({
					method: API + "change_person",
					args: { user: person.name, ...values },
					btn: dialog.get_primary_btn(),
				});
				dialog.hide();
				this.refresh();
			},
		});
		dialog.show();
	}

	async password(person) {
		const { message } = await frappe.call(API + "get_password_link", { user: person.name });
		erpnext.show_password_link({ link: message }, person.full_name);
	}

	async toggle(person) {
		const save = async () => {
			await frappe.xcall(API + "change_person", { user: person.name, enabled: person.enabled ? 0 : 1 });
			this.refresh();
		};
		if (!person.enabled) return save();
		frappe.confirm(
			__("{0} cannot sign in any more. What they made stays. Switch the login off?", [
				esc(person.full_name).bold(),
			]),
			save
		);
	}
}
