# Copyright (c) 2026, Inovix Labs and contributors
# For license information, please see license.txt

"""Creates, limits, suspends and removes the customers' sites, always in the background."""

import json
import subprocess
import sys

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, cint, date_diff, now_datetime, today
from frappe.utils.password import get_decrypted_password, remove_encrypted_password

from erpnext.owner_panel import customer_emails
from erpnext.owner_panel.access import ensure_owner_site, is_owner_site
from erpnext.owner_panel.limits import get_limits
from erpnext.owner_panel.site_runner import RESULT

CREATION_TIMEOUT = 30 * 60
# customers whose site exists
WITH_SITE = ("Trial", "Active", "Suspended")
TRIAL_ENDED = "The trial has ended."


def run_tasks(tasks: list[dict], timeout: int = CREATION_TIMEOUT) -> list[dict]:
	"""Hand the tasks to `site_runner`. One result for each task, in the same order."""
	ensure_owner_site()
	process = subprocess.run(
		[sys.executable, "-m", "erpnext.owner_panel.site_runner"],
		input=json.dumps(tasks, default=str),
		capture_output=True,
		text=True,
		cwd=frappe.local.sites_path,
		timeout=timeout,
	)
	for line in reversed(process.stdout.splitlines()):
		if line.startswith(RESULT):
			results = json.loads(line.removeprefix(RESULT))
			break
	else:
		return [
			{"ok": False, "error": process.stderr[-2000:] or _("The process stopped.")} for _task in tasks
		]

	if not all(result["ok"] for result in results):
		frappe.log_error(
			title="Owner Panel: a task on a customer's site failed", message=process.stderr[-20000:]
		)
	return results


def get_database_access() -> dict:
	"""The account that may create databases. Only the owner's site has it in its config."""
	conf = frappe.conf
	if not conf.get("owner_panel_db_password"):
		frappe.throw(_("The database account for new sites is missing. Run bench setup-owner-panel again."))
	return {
		"username": conf.get("owner_panel_db_username") or "root",
		"password": conf.get("owner_panel_db_password"),
		"scope": conf.get("owner_panel_db_user_scope"),
	}


# creating


def start_creation(customer: str) -> None:
	frappe.enqueue(
		create_customer_site,
		customer=customer,
		queue="long",
		timeout=CREATION_TIMEOUT + 60,
		job_id=f"create_customer_site::{customer}",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def create_customer_site(customer: str) -> None:
	doc = frappe.get_doc("Customer Site", customer, for_update=True)
	if doc.status != "Creating":
		return
	frappe.db.commit()  # nosemgrep -- free the row, creating takes minutes

	try:
		password = get_decrypted_password("Customer Site", customer, "password", raise_exception=False)
		made_password = None if password else frappe.generate_hash(length=14)
		trial_days = frappe.db.get_value("Site Plan", doc.plan, "trial_days")
		doc.trial_ends_on = add_days(today(), trial_days) if trial_days else None
		doc.status = "Trial" if trial_days else "Active"

		result = run_tasks(
			[
				{
					"task": "create",
					"site": doc.site_name,
					"database": get_database_access(),
					"site_plan": get_site_plan_of(doc),
					"organization": doc.organization,
					"contact_name": doc.contact_name,
					"email": doc.email,
					"password": password or made_password,
					"country": doc.country,
				}
			]
		)[0]
		if not result["ok"]:
			raise frappe.ValidationError(result["error"])
	except Exception as error:
		frappe.db.rollback()
		frappe.log_error(title=f"Creating the site of {customer} failed")
		update(customer, status="Failed", error=str(error)[-2000:])
		frappe.db.commit()  # nosemgrep -- end of a background job
		return

	remove_encrypted_password("Customer Site", customer, "password")
	if made_password:
		frappe.get_doc("Customer Site", customer).keep_handover_password(made_password)
	update(
		customer,
		status=doc.status,
		trial_ends_on=doc.trial_ends_on,
		password=None,
		error=None,
		ready_on=now_datetime(),
		users_used=1,
		usage_checked_on=now_datetime(),
	)
	frappe.db.commit()  # nosemgrep -- the site exists now, whatever happens to the email

	# the plan may have been changed in the meantime
	apply_plans([customer])
	customer_emails.send_ready(frappe.get_doc("Customer Site", customer))


def update(customer: str, **values) -> None:
	# someone may have the form open, and what happens in the background should not stop them from saving
	frappe.db.set_value("Customer Site", customer, values, update_modified=False)
	frappe.publish_realtime(
		"customer_site_changed", doctype="Customer Site", docname=customer, after_commit=True
	)


def can_send_email() -> bool:
	from frappe.email.doctype.email_account.email_account import EmailAccount

	return bool(EmailAccount.find_outgoing(_raise_error=False))


# limits and suspension


def get_site_plan_of(doc) -> dict:
	"""What `erpnext.setup.site_plan` reads on the customer's site."""
	settings = frappe.get_cached_doc("Owner Panel Settings")
	limits = get_limits(doc if doc.own_limits else frappe.get_doc("Site Plan", doc.plan))
	suspended = doc.status == "Suspended"
	return {
		"name": doc.plan,
		"suspended": int(suspended),
		"suspended_because": doc.status_reason if suspended else None,
		"trial_ends_on": str(doc.trial_ends_on) if doc.status == "Trial" and doc.trial_ends_on else None,
		"trial_notice_days": settings.trial_notice_days,
		"support_contact": settings.support_contact,
		**limits,
	}


def apply_plans_later(customers: list[str]) -> None:
	if customers:
		frappe.enqueue(apply_plans, customers=customers, queue="long", enqueue_after_commit=True)


def apply_plans(customers: list[str]) -> None:
	docs = [frappe.get_doc("Customer Site", customer) for customer in customers]
	docs = [doc for doc in docs if doc.status in WITH_SITE]
	if not docs:
		return

	tasks = [{"task": "set_plan", "site": doc.site_name, "site_plan": get_site_plan_of(doc)} for doc in docs]
	for doc, result in zip(docs, run_tasks(tasks), strict=True):
		update(doc.name, error=None if result["ok"] else result["error"])


# removing


def remove_customer_site(customer: str) -> None:
	doc = frappe.get_doc("Customer Site", customer)
	if doc.status != "Removed":
		return
	result = run_tasks([{"task": "remove", "site": doc.site_name, "database": get_database_access()}])[0]
	update(customer, error=None if result["ok"] else result["error"])
	if result["ok"]:
		customer_emails.send_closed(doc)


# every hour


def check_customer_sites() -> None:
	if not is_owner_site():
		return

	end_trials()
	remind_of_trial_end()
	fail_stuck_creations()
	delete_unconfirmed()
	check_usage()


def end_trials() -> None:
	for customer in frappe.get_all(
		"Customer Site", {"status": "Trial", "trial_ends_on": ("<", today())}, pluck="name"
	):
		frappe.get_doc("Customer Site", customer).end_trial()


def remind_of_trial_end() -> None:
	"""Write once for each end of a trial: on the first day of the notice, or halfway through a short trial."""
	if not customer_emails.are_on():
		return
	notice = cint(frappe.db.get_single_value("Owner Panel Settings", "trial_notice_days"))
	for trial in frappe.get_all(
		"Customer Site",
		{"status": "Trial", "trial_ends_on": ("between", [today(), add_days(today(), notice)])},
		["name", "trial_ends_on", "reminded_of", "ready_on"],
	):
		days_left = date_diff(trial.trial_ends_on, today())
		length = date_diff(trial.trial_ends_on, trial.ready_on) if trial.ready_on else 0
		if trial.reminded_of == trial.trial_ends_on or (length and days_left > length / 2):
			continue
		update(trial.name, reminded_of=trial.trial_ends_on)
		customer_emails.send_trial_ends_soon(frappe.get_doc("Customer Site", trial.name))


def fail_stuck_creations() -> None:
	"""The job was lost, for example because the server restarted."""
	too_long_ago = add_to_date(now_datetime(), seconds=-2 * CREATION_TIMEOUT)
	for customer in frappe.get_all(
		"Customer Site", {"status": "Creating", "modified": ("<", too_long_ago)}, pluck="name"
	):
		update(customer, status="Failed", error=_("Creating the site was interrupted. Try again."))


def delete_unconfirmed() -> None:
	days = frappe.db.get_single_value("Owner Panel Settings", "unconfirmed_days")
	if not days:
		return
	for customer in frappe.get_all(
		"Customer Site",
		{"status": "Waiting for Email", "creation": ("<", add_days(now_datetime(), -days))},
		pluck="name",
	):
		frappe.delete_doc("Customer Site", customer, ignore_permissions=True)


def check_usage(customers: list[str] | None = None) -> None:
	filters = {"status": ("in", WITH_SITE)}
	if customers:
		filters["name"] = ("in", customers)
	sites = frappe.get_all("Customer Site", filters, ["name", "site_name"])
	if not sites:
		return

	results = run_tasks([{"task": "usage", "site": site.site_name} for site in sites])
	for site, result in zip(sites, results, strict=True):
		if result.pop("ok"):
			update(site.name, usage_checked_on=now_datetime(), **result)
