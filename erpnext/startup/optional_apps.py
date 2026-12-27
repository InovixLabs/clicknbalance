"""Menu entries of apps that a site may or may not have, such as POS Awesome."""

# address in our own menu: the page another app brings
OPTIONAL_PAGES = {"/app/posapp": "posapp"}


def hide_unavailable_pages(bootinfo):
	"""Take an entry out of the menu when its app is not installed or the user may not open its page.

	The entries are plain addresses, because a till needs the whole window and a page opened from the menu
	keeps the menu beside it. The desk does not check who may open an address, so that is done here."""
	allowed = bootinfo.get("page_info") or {}
	unavailable = {address for address, page in OPTIONAL_PAGES.items() if page not in allowed}
	if not unavailable:
		return
	for sidebar in (bootinfo.get("module_sidebars") or {}).values():
		sidebar["items"] = [item for item in sidebar["items"] if item.get("url") not in unavailable]
