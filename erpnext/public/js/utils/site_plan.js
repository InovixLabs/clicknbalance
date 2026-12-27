// Tells people on a customer's site when their trial is about to end (`erpnext/setup/site_plan.py`).
$(document).on("app_ready", () => {
	const plan = frappe.boot.site_plan;
	if (plan?.trial_days_left === undefined) return;

	const days = plan.trial_days_left;
	const message =
		days === 0
			? __("Your trial ends today.")
			: days === 1
			? __("Your trial ends tomorrow.")
			: __("Your trial ends in {0} days.", [days]);
	const contact = plan.support_contact
		? " " + frappe.utils.escape_html(plan.support_contact).replace(/\n/g, " · ")
		: "";
	frappe.show_alert({ message: message + contact, indicator: "orange" }, 15);
});
