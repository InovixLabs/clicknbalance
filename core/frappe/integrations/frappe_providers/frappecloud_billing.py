# Copyright (c) 2026, InovixLabs
# License: MIT. See LICENSE

"""Add-on apps ask these. ClickNBalance has no connection to another company's hosting service."""

import frappe


def is_fc_site() -> bool:
	return False


@frappe.whitelist()
def current_site_info() -> None:
	return None
