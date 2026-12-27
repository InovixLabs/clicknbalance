"""The calls with which the framework and add-on apps report usage. ClickNBalance sends nobody usage data, so
they do nothing. Errors are reported only to the Sentry server a site's operator sets up (`frappe.utils.sentry`).
"""

import frappe
from frappe.utils import getdate
from frappe.utils.caching import site_cache

# add-on apps (e.g. Insights) import this name to ask if usage reports are on; the answer is always no
from .pulse.client import is_enabled as is_pulse_enabled


def add_bootinfo(bootinfo):
	bootinfo.telemetry_site_age = site_age()
	bootinfo.telemetry_provider = []


def capture(event, app, **kwargs):
	pass


def capture_doc(doc, action):
	pass


@site_cache(ttl=60 * 60 * 12)
def site_age():
	try:
		est_creation = frappe.db.get_value("User", "Administrator", "creation")
		return (getdate() - getdate(est_creation)).days + 1
	except Exception:
		pass
