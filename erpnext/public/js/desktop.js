// Added to the framework's start screen (`page_js` hook): its menu under the picture of the user offers our
// support instead of the framework's.
const make_menu_of_framework = DesktopPage.prototype.setup_avatar;

DesktopPage.prototype.setup_avatar = function () {
	const Dropdown = frappe.ui.Dropdown;
	frappe.ui.Dropdown = class extends Dropdown {
		constructor(settings) {
			const options = settings.options.map((item) =>
				item.icon === "life-buoy"
					? { ...item, label: __("ClickNBalance Support"), onclick: erpnext.branding.write_to_support }
					: item
			);
			super({ ...settings, options });
		}
	};
	try {
		make_menu_of_framework.call(this);
	} finally {
		frappe.ui.Dropdown = Dropdown;
	}
};
