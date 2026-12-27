# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

"""What a plan, or a customer with own limits, allows: shared by Site Plan and Customer Site."""

import frappe


def validate_modules(doc) -> None:
	"""A part of a section needs the section. No list is kept while all modules are included."""
	if doc.all_modules:
		doc.modules = []
		return

	chosen = {row.module for row in doc.modules}
	for module in list(chosen):
		section = frappe.get_cached_value("Plan Module", module, "part_of")
		if section and section not in chosen:
			doc.append("modules", {"module": section})
			chosen.add(section)


def get_limits(doc) -> dict:
	return {
		"max_users": doc.max_users or 0,
		"max_companies": doc.max_companies or 0,
		"modules": None if doc.all_modules else sorted(row.module for row in doc.modules),
	}
