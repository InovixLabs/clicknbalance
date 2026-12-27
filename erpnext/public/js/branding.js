frappe.provide("erpnext.branding");
erpnext.branding.write_to_support = () => {
	window.location.href = `mailto:${frappe.boot.branding.support_email}`;
};
