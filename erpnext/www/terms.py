# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

from frappe import _

from erpnext.owner_panel.legal import set_page_context

no_cache = 1


def get_context(context):
	return set_page_context(context, "terms_text", _("Terms of Service"))
