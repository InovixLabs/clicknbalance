// System Settings and the "Connect AI" tab in My Settings show the same help, so it is kept
// here and not written twice.
frappe.provide("frappe.ui");

frappe.ui.ai_agent_help = {
	mcp_endpoint() {
		return `${frappe.urllib.get_base_url()}/api/v2/mcp`;
	},

	other_programs_html() {
		return `<p>${__(
			"Programs can also connect with an API key. A System Manager can create one on the form of a user, under API Access."
		)}</p>`;
	},
};
