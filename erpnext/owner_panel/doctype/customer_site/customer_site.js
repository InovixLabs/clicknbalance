// Copyright (c) 2026, Inovix Labs and contributors
// For license information, please see license.txt

frappe.ui.form.on("Customer Site", {
	setup(frm) {
		frm.set_query("plan", () => ({ filters: { enabled: 1 } }));
		frappe.realtime.on("customer_site_changed", () => !frm.is_dirty() && frm.reload_doc());
	},

	onload(frm) {
		if (frm.is_new() && !frm.doc.country) {
			frappe.db
				.get_single_value("Owner Panel Settings", "default_country")
				.then((country) => country && frm.set_value("country", country));
		}
	},

	refresh(frm) {
		if (frm.is_new()) return;
		const { status } = frm.doc;
		const has_site = ["Trial", "Active", "Suspended"].includes(status);

		frm.toggle_enable(["organization", "contact_name", "email", "country"], status === "Failed");
		frm.toggle_enable("trial_ends_on", status === "Trial");

		if (status === "Creating") {
			frm.dashboard.set_headline(
				__("The site is being created. This takes a few minutes, and this page updates by itself.")
			);
			poll(frm);
		}
		if (frm.doc.error && has_site) {
			frm.dashboard.set_headline(
				__("The last change did not reach the customer's site. Save again to repeat it."),
				"red"
			);
		}

		if (has_site) {
			frm.add_custom_button(__("Open Site"), () => window.open(frm.doc.site_url, "_blank"));
			frm.add_custom_button(__("Check Usage"), () =>
				frm.call({ doc: frm.doc, method: "check_usage", freeze: true }).then(() => frm.reload_doc())
			);
		}
		if (frm.doc.handover_password) {
			frm.add_custom_button(__("Show Password"), () => show_password(frm));
		}
		if (status === "Trial") {
			frm.add_custom_button(__("Make Active"), () =>
				frappe.confirm(
					__("End the trial and make {0} an active customer?", [org(frm)]),
					() => run(frm, "reactivate")
				)
			);
		}
		if (["Trial", "Active"].includes(status)) {
			frm.add_custom_button(__("Suspend"), () => suspend(frm));
		}
		if (status === "Suspended") {
			frm.add_custom_button(__("Reactivate"), () => reactivate(frm)).addClass("btn-primary");
		}
		if (status === "Failed") {
			frm.add_custom_button(__("Try Again"), () => run(frm, "try_again")).addClass("btn-primary");
		}
		if (has_site) {
			frm.page.add_menu_item(__("Remove Site"), () => remove_site(frm));
		}
	},
});

function org(frm) {
	return frappe.utils.escape_html(frm.doc.organization).bold();
}

function run(frm, method, args) {
	return frm.call({ doc: frm.doc, method, args, freeze: true }).then(() => frm.refresh());
}

// for when live updates do not reach the browser
function poll(frm) {
	const name = frm.doc.name;
	setTimeout(() => {
		if (cur_frm === frm && frm.doc.name === name && frm.doc.status === "Creating" && !frm.is_dirty()) {
			frm.reload_doc();
		}
	}, 10000);
}

function suspend(frm) {
	frappe.prompt(
		{
			fieldname: "reason",
			fieldtype: "Small Text",
			label: __("Reason"),
			description: __("The users of the customer see this. Nothing is deleted."),
		},
		({ reason }) => run(frm, "suspend", { reason }),
		__("Suspend {0}", [frm.doc.organization]),
		__("Suspend")
	);
}

function reactivate(frm) {
	frappe.prompt(
		{
			fieldname: "trial_ends_on",
			fieldtype: "Date",
			label: __("Trial Until"),
			description: __("Leave it empty to make them an active customer."),
		},
		({ trial_ends_on }) => run(frm, "reactivate", { trial_ends_on }),
		__("Reactivate {0}", [frm.doc.organization]),
		__("Reactivate")
	);
}

function remove_site(frm) {
	frappe.prompt(
		[
			{
				fieldtype: "HTML",
				options: __(
					"This deletes the site of {0} for all of its users. A backup is kept on the server, in archived/sites.",
					[org(frm)]
				),
			},
			{
				fieldname: "web_address",
				fieldtype: "Data",
				reqd: 1,
				label: __("Type {0} to confirm", [frm.doc.web_address]),
			},
		],
		({ web_address }) => run(frm, "remove_site", { web_address }),
		__("Remove Site"),
		__("Remove Site")
	);
}

function show_password(frm) {
	frappe.confirm(
		__("The password is shown once and then deleted here. Copy it for the customer. Show it now?"),
		() =>
			frm.call({ doc: frm.doc, method: "show_password" }).then(({ message }) => {
				frappe.msgprint({
					title: __("First Administrator"),
					message: `<p>${__("Email")}: <b>${frappe.utils.escape_html(frm.doc.email)}</b></p>
						<p>${__("Password")}: <code>${frappe.utils.escape_html(message || "")}</code></p>`,
				});
				frm.reload_doc();
			})
	);
}
