# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

"""Works on another site of this server, for the owner panel.

Runs as its own process (`python -m erpnext.owner_panel.site_runner`), because one process should not switch
between the databases of two sites. It reads its task from standard input, so no password shows in the list of
processes, and prints its result as the last line.
"""

import json
import os
import sys
import traceback

import frappe
from frappe.utils import cint

RESULT = "RESULT:"


def create(
	site: str,
	database: dict,
	site_plan: dict,
	organization: str,
	contact_name: str,
	email: str,
	password: str,
	country: str,
) -> dict:
	"""Make the site with its first administrator. Leaves nothing behind when it fails."""
	from frappe.installer import _new_site, update_site_config
	from frappe.utils import CallbackManager

	if os.path.exists(site):
		raise frappe.ValidationError(f"{site} already exists.")

	rollback = CallbackManager()
	try:
		frappe.init(site, new_site=True)
		_new_site(
			None,
			site,
			db_root_username=database["username"],
			db_root_password=database["password"],
			mariadb_user_host_login_scope=database.get("scope"),
			# nobody needs it: the customer has an administrator, and the server can always set a new one
			admin_password=frappe.generate_hash(length=32),
			install_apps=["erpnext"],
			rollback_callback=rollback,
		)
		frappe.destroy()

		frappe.init(site)
		frappe.connect()
		update_site_config("site_plan", site_plan)
		prepare_site(organization, contact_name, email, password, country)
		frappe.db.commit()
		frappe.clear_cache()
	except BaseException:
		if getattr(frappe.local, "db", None):
			frappe.db.close()
		frappe.flags.root_login = database["username"]
		frappe.flags.root_password = database["password"]
		rollback.run()
		raise
	return {}


def prepare_site(organization: str, contact_name: str, email: str, password: str, country: str) -> None:
	from frappe.desk.page.setup_wizard.setup_wizard import create_or_update_user
	from frappe.utils.scheduler import enable_scheduler

	from erpnext.owner_panel.access import ROLE
	from erpnext.owner_panel.setup import set_region

	set_region(country)
	create_or_update_user({"email": email, "full_name": contact_name, "password": password})
	# it does nothing here, but it would confuse
	frappe.get_doc("User", {"email": email}).remove_roles(ROLE)
	# the setup wizard starts with it
	frappe.db.set_default("company_name", organization)
	# people join a customer's site by invitation only
	frappe.db.set_single_value("Website Settings", "disable_signup", 1)
	enable_scheduler()


def set_plan(site: str, site_plan: dict) -> dict:
	from frappe.installer import update_site_config

	open_site(site)
	update_site_config("site_plan", site_plan)
	# nothing runs in the background while a site is suspended
	update_site_config("pause_scheduler", 1 if site_plan["suspended"] else "None")
	frappe.clear_cache()
	return {}


def usage(site: str) -> dict:
	from erpnext.setup.site_plan import count_companies, count_users

	open_site(site)
	last_active = frappe.db.get_value(
		"User", {"name": ("not in", frappe.STANDARD_USERS)}, [{"MAX": "last_active", "as": "at"}], as_dict=True
	)
	return {
		"users_used": count_users(),
		"companies_used": count_companies(),
		"last_active": last_active and last_active.at and str(last_active.at),
	}


def remove(site: str, database: dict) -> dict:
	"""Back the site up, delete its database and move its folder to `archived/sites`."""
	from frappe.commands.site import _drop_site

	if not os.path.exists(site):
		return {}
	_drop_site(site, database["username"], database["password"])
	return {}


def open_site(site: str) -> None:
	frappe.init(site)
	frappe.connect()


TASKS = {"create": create, "set_plan": set_plan, "usage": usage, "remove": remove}


def main() -> None:
	results = []
	for task in json.load(sys.stdin):
		try:
			result = TASKS[task.pop("task")](**task)
			results.append({"ok": True, **(result or {})})
		except (Exception, SystemExit) as error:
			traceback.print_exc()
			results.append({"ok": False, "error": f"{type(error).__name__}: {error}"})
		finally:
			frappe.destroy()
	print(f"\n{RESULT}{json.dumps(results)}", flush=True)


if __name__ == "__main__":
	main()
