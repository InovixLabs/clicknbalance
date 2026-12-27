# Copyright (c) 2026, InovixLabs
# License: MIT. See LICENSE

"""The names and addresses of the product, in one place."""

PRODUCT = "ClickNBalance"
COMPANY = "InovixLabs"
SUPPORT_EMAIL = "support@inovixlabs.com"
SOURCE_URL = "https://github.com/InovixLabs/clicknbalance"


def add_to_boot(bootinfo) -> None:
	"""For the scripts of the desk (`extend_bootinfo` hook)."""
	bootinfo.branding = {
		"product": PRODUCT,
		"company": COMPANY,
		"support_email": SUPPORT_EMAIL,
		"source_url": SOURCE_URL,
	}
