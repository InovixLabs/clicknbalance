import frappe
from frappe.tests import UnitTestCase

from erpnext.startup.optional_apps import hide_unavailable_pages


class TestOptionalApps(UnitTestCase):
	def get_labels(self, pages):
		rows = [
			{"label": "Open Point of Sale", "link_type": "Page", "link_to": "point-of-sale"},
			{"label": "Open POS Awesome", "link_type": "URL", "url": "/app/posapp"},
			{"label": "POS Profile", "link_type": "DocType", "link_to": "POS Profile"},
		]
		bootinfo = frappe._dict(page_info=pages, module_sidebars={"Sales": {"items": rows}})
		hide_unavailable_pages(bootinfo)
		return [row["label"] for row in bootinfo.module_sidebars["Sales"]["items"]]

	def test_entry_is_left_out_without_the_page(self):
		self.assertEqual(self.get_labels({}), ["Open Point of Sale", "POS Profile"])

	def test_entry_stays_with_the_page(self):
		pages = {"posapp": {"title": "POS Awesome"}}
		self.assertEqual(self.get_labels(pages), ["Open Point of Sale", "Open POS Awesome", "POS Profile"])
