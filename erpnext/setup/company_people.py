# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

"""The people of a company, as far as its owner manages them on My Staff."""

import frappe
from frappe import _
from frappe.utils import validate_email_address

from erpnext.setup.company_access import (
	OWNER_PROFILE,
	OWNER_ROLE,
	SITE_ROLES,
	get_companies,
	get_limits,
	is_administrator,
	is_limited,
	limit_to_companies,
)


def ensure_manager() -> None:
	if not is_administrator() and not (is_limited() and OWNER_ROLE in frappe.get_roles()):
		frappe.throw(_("Only the owner of a company can manage its people."), frappe.PermissionError)


def get_my_companies() -> list[str]:
	companies = get_companies()
	return frappe.get_all("Company", pluck="name", order_by="name") if companies is None else list(companies)


def get_profiles() -> list[str]:
	"""Role profiles an owner may give: none that reaches beyond a company."""
	reach = frappe.get_all(
		"Has Role",
		filters={"parenttype": "Role Profile", "role": ("in", sorted(SITE_ROLES))},
		pluck="parent",
		distinct=True,
	)
	names = frappe.get_all(
		"Role Profile", filters={"name": ("not in", [*reach, ""])}, pluck="name", order_by="name"
	)
	return sorted(names, key=lambda name: name != OWNER_PROFILE)


def get_people(companies: list[str]) -> list[frappe._dict]:
	"""People who work in these companies only, so not those who reach further than the person asking."""
	mine = set(companies)
	reach_further = set(
		frappe.get_all(
			"Has Role", filters={"parenttype": "User", "role": ("in", sorted(SITE_ROLES))}, pluck="parent"
		)
	)
	limits = {
		user: names
		for user, names in get_limits().items()
		if names and set(names) <= mine and user not in reach_further
	}
	if not limits:
		return []
	people = frappe.get_all(
		"User",
		filters={"name": ("in", sorted(limits)), "user_type": "System User"},
		fields=["name", "email", "full_name", "enabled", "last_active", "user_image"],
		order_by="enabled desc, full_name",
	)
	profiles = {}
	for row in frappe.get_all(
		"User Role Profile", filters={"parent": ("in", sorted(limits))}, fields=["parent", "role_profile"]
	):
		profiles.setdefault(row.parent, []).append(row.role_profile)
	owners = set(
		frappe.get_all(
			"Has Role",
			filters={"parenttype": "User", "role": OWNER_ROLE, "parent": ("in", sorted(limits))},
			pluck="parent",
		)
	)
	for person in people:
		person.companies = list(limits[person.name])
		person.profiles = profiles.get(person.name, [])
		person.is_owner = person.name in owners
	return people


@frappe.whitelist()
def get_staff() -> dict:
	ensure_manager()
	companies = get_my_companies()
	return {
		"people": get_people(companies),
		"companies": companies,
		"profiles": get_profiles(),
		"me": frappe.session.user,
	}


@frappe.whitelist(methods=["POST"])
def add_person(
	email: str,
	full_name: str,
	profile: str,
	companies: list | str | None = None,
	send_email: int | str | bool = 1,
) -> dict:
	ensure_manager()
	mine = get_my_companies()
	companies = check_companies(frappe.parse_json(companies) if companies else [], mine)
	check_profile(profile)
	return create_person(email, full_name, profile, companies, bool(int(send_email)))


def create_person(email: str, full_name: str, profile: str, companies: list[str], send_email: bool) -> dict:
	email = validate_email_address((email or "").strip().lower(), throw=True)
	if not (full_name or "").strip():
		frappe.throw(_("Enter the name of the person."))
	if frappe.db.exists("User", {"email": email}):
		frappe.throw(_("{0} has a login already. Use another email address.").format(frappe.bold(email)))

	first_name, _space, last_name = full_name.strip().partition(" ")
	user = frappe.new_doc("User")
	user.update(
		{
			"email": email,
			"first_name": first_name,
			"last_name": last_name,
			"user_type": "System User",
			"send_welcome_email": 0,
			"role_profiles": [{"role_profile": profile}],
		}
	)
	user.flags.no_welcome_mail = True
	user.insert(ignore_permissions=True)
	limit_to_companies(user.name, companies)

	return {"user": user.name, "link": send_password_link(user) if send_email else user._reset_password()}


def send_password_link(user) -> str | None:
	"""Email the link for the first password. The caller gets the link when there is no way to send it."""
	if not frappe.db.exists(
		"Email Account", {"enable_outgoing": 1, "default_outgoing": 1}
	) and not frappe.conf.get("mail_server"):
		return user._reset_password()
	user.send_welcome_mail_to_user()
	return None


@frappe.whitelist(methods=["POST"])
def change_person(
	user: str,
	profile: str | None = None,
	companies: list | str | None = None,
	enabled: int | str | None = None,
) -> None:
	person = get_person(user)
	if user == frappe.session.user:
		frappe.throw(_("Somebody else has to change your own access."))
	if enabled is not None:
		person.enabled = int(enabled)
	if profile and [row.role_profile for row in person.role_profiles] != [profile]:
		check_profile(profile)
		person.set("role_profiles", [{"role_profile": profile}])
		# the menu follows the profile
		person.module_profile = None
		person.set("block_modules", [])
	person.save(ignore_permissions=True)
	if companies:
		limit_to_companies(user, check_companies(frappe.parse_json(companies), get_my_companies()))


@frappe.whitelist(methods=["POST"])
def get_password_link(user: str) -> str:
	"""A new link to choose a password, to hand over without email."""
	person = get_person(user)
	if not person.enabled:
		frappe.throw(_("Switch the login on first."))
	return person._reset_password()


def get_person(user: str):
	"""Someone the person asking manages. Anybody else does not exist for them."""
	ensure_manager()
	if user not in {person.name for person in get_people(get_my_companies())}:
		frappe.throw(_("This is not one of your people."), frappe.PermissionError)
	person = frappe.get_doc("User", user)
	if OWNER_ROLE in {row.role for row in person.roles} and not is_administrator():
		frappe.throw(_("Only the administrator can change the login of an owner."), frappe.PermissionError)
	return person


def check_profile(profile: str) -> None:
	if profile not in get_profiles():
		frappe.throw(_("Choose what the person does."), frappe.PermissionError)


def check_companies(companies: list[str], mine: list[str]) -> list[str]:
	if not companies and len(mine) == 1:
		return mine
	if not companies:
		frappe.throw(_("Choose the company of the person."))
	if set(companies) - set(mine):
		frappe.throw(_("Choose one of your companies."), frappe.PermissionError)
	return companies
