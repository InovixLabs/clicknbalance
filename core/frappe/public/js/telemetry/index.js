class TelemetryManager {
	constructor() {
		this.enabled = frappe.boot.enable_telemetry || false;
	}

	// Screens call this to report usage. ClickNBalance sends nobody usage data.
	capture() {}

	disable() {
		this.enabled = false;
	}

	can_enable() {
		return Boolean(frappe.boot.sentry_dsn);
	}
}

frappe.telemetry = new TelemetryManager();
