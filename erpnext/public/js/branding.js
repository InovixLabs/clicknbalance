// Puts our name and address where the framework's scripts have their own. `erpnext/setup/branding.py` has
// the values, and texts that can be translated are in `erpnext/translations/en.csv`.

const support_email = () => frappe.boot.branding?.support_email;

// the framework's lists of links to its documentation
frappe.provide("frappe.help.help_links");
frappe.help.help_links = {};

// "Report bug" on forms that are marked beta opens the framework's public issue list
if (frappe.ui.form?.Form) {
	frappe.ui.form.Form.prototype.show_report_bug_link = function () {};
}

if (frappe.ui.ai_agent_help) {
	frappe.ui.ai_agent_help.docs_link_html = () => __("documentation of your AI client");
	frappe.ui.ai_agent_help.frappectl_html = () =>
		`<p>${__(
			"Programs can also connect with an API key. A System Manager can create one on the form of a user, under API Access."
		)}</p>`;
}

frappe.ui.form.on("Server Script", {
	refresh(frm) {
		const $link = frm.get_field("help_html")?.$wrapper.find('a[href*="github.com/frappe/payments"]');
		$link?.closest("p").text(__("Payment processing events have a special state."));
	},
});

// a click on one of the links that `branding.scss` shows as plain text, also with the keyboard
const OUTSIDE = /(^|\.)(frappe\.io|frappecloud\.com|frappeframework\.com|erpnext\.com)$/;
const is_outside = (link) => OUTSIDE.test(link.hostname) || link.href.startsWith("https://github.com/frappe/");
const HELP = ".msgprint, .help-box, .form-message, .form-dashboard, #page-permission-manager, .modal-body .form-layout";
document.addEventListener(
	"click",
	(event) => {
		const link = event.target.closest?.("a[href]");
		if (link && is_outside(link) && link.closest(HELP) && !link.closest(".ql-editor")) {
			event.preventDefault();
			event.stopPropagation();
		}
	},
	true
);

frappe.provide("erpnext.branding");
erpnext.branding.write_to_support = () => {
	window.location.href = `mailto:${support_email()}`;
};
