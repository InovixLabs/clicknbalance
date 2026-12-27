// ClickNBalance's own About dialog, in place of the framework's (Help menu > About).
frappe.provide("frappe.ui.misc");

frappe.ui.misc.about = function () {
	if (!frappe.ui.misc.about_dialog) {
		const { company, support_email } = frappe.boot.branding;
		const dialog = new frappe.ui.Dialog({ title: __("About") });
		const version = frappe.boot.versions?.erpnext;
		$(dialog.body).html(
			`<div class="flex flex-col items-center gap-3 py-4 text-center">
				<img src="/assets/erpnext/images/clicknbalance-logo.svg" alt="ClickNBalance" style="max-width: 260px">
				${version ? `<p class="text-muted m-0">${__("Version {0}", [version])}</p>` : ""}
				<p class="m-0">${__("Developed and maintained by {0}", [company])}</p>
				<p class="m-0">${__("Support")}: <a href="mailto:${support_email}">${support_email}</a></p>
				<p class="m-0"><a href="/legal-notices" target="_blank">${__("Legal notices")}</a></p>
			</div>`
		);
		frappe.ui.misc.about_dialog = dialog;
	}
	frappe.ui.misc.about_dialog.show();
};
