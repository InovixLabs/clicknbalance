# Copyright (c) 2026, InovixLabs
# License: MIT. See LICENSE

"""Add-on apps call these to report usage. ClickNBalance sends nobody usage data, so nothing happens."""

from typing import Any

import frappe


def is_enabled() -> bool:
	return False


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"], rate_limit=None)  # nosemgrep: guest-whitelisted-method  # fmt: skip
def boot_config() -> dict[str, bool]:
	return {"enabled": False}


def capture(event_name: str, app: str | None = None, *args: Any, **kwargs: Any) -> None:
	pass


def identify(properties: str | dict[str, Any] | None = None) -> None:
	pass


def alias(previous_id: str) -> None:
	pass
