# Copyright (c) 2026, InovixLabs
# For license information, please see license.txt

"""What we write to an organization about its site, from signing up to closing."""

import frappe
from frappe import _
from frappe.utils import format_date, get_url

from erpnext.owner_panel.legal import get_legal_links
from erpnext.setup.branding import COMPANY, PRODUCT
from erpnext.setup.site_plan import find_email


def send_confirmation(customer) -> None:
	send(
		customer,
		subject=_("Confirm your email address"),
		lines=[
			_(
				"Thank you for choosing {0}. Confirm your email address, and we will create the site of {1}."
			).format(PRODUCT, customer.organization)
		],
		button=(_("Confirm email address"), get_url(f"/signup?confirm={customer.email_key}")),
		note=_("If you did not sign up, you can ignore this email."),
		now=True,
	)


def send_ready(customer) -> None:
	lines = [_("The site of {0} is ready.").format(customer.organization)]
	if customer.handover_password:
		lines.append(
			_("Sign in with {0}. You get your first password from us separately.").format(customer.email)
		)
	else:
		lines.append(
			_("Sign in with {0} and the password you chose when you signed up.").format(customer.email)
		)
	if customer.status == "Trial":
		lines.append(
			_("Your free trial runs until the end of {0}.").format(show_date(customer.trial_ends_on))
		)
	lines.append(
		_("The first screens help you to set up your company. After that you can invite your colleagues.")
	)
	send_if_possible(
		customer,
		subject=_("Welcome to {0}: your site is ready").format(PRODUCT),
		lines=lines,
		button=(_("Open my site"), customer.site_url),
	)


def send_trial_ends_soon(customer) -> None:
	send_about_site(
		customer,
		subject=_("Your {0} trial ends on {1}").format(PRODUCT, show_date(customer.trial_ends_on)),
		lines=[
			_("The site of {0} works until the end of that day.").format(customer.organization),
			_(
				"To keep using it, reply to this email. If you do nothing, the site is suspended and no data is deleted."
			),
		],
		button=(_("Open my site"), customer.site_url),
	)


def send_trial_ended(customer) -> None:
	send_about_site(
		customer,
		subject=_("Your {0} trial has ended").format(PRODUCT),
		lines=[
			_("The site of {0} is suspended, so nobody can sign in. Your data is safe.").format(
				customer.organization
			),
			_("Reply to this email to use it again."),
		],
	)


def send_suspended(customer) -> None:
	lines = [
		_("The site of {0} is suspended, so nobody can sign in. Your data is safe.").format(
			customer.organization
		)
	]
	if customer.status_reason:
		lines.append(_("Reason: {0}").format(customer.status_reason))
	lines.append(_("Reply to this email to use it again."))
	send_about_site(customer, subject=_("Your {0} site is suspended").format(PRODUCT), lines=lines)


def send_open_again(customer) -> None:
	lines = [_("Everyone at {0} can sign in again.").format(customer.organization)]
	if customer.status == "Trial":
		lines.append(
			_("Your free trial runs until the end of {0}.").format(show_date(customer.trial_ends_on))
		)
	send_about_site(
		customer,
		subject=_("Your {0} site is open again").format(PRODUCT),
		lines=lines,
		button=(_("Open my site"), customer.site_url),
	)


def send_trial_became_active(customer) -> None:
	send_about_site(
		customer,
		subject=_("Welcome as a {0} customer").format(PRODUCT),
		lines=[
			_("The trial of {0} is over, and your site stays open. You do not need to do anything.").format(
				customer.organization
			)
		],
		button=(_("Open my site"), customer.site_url),
	)


def send_closed(customer) -> None:
	send_about_site(
		customer,
		subject=_("Your {0} site is closed").format(PRODUCT),
		lines=[
			_("The site of {0} at {1} is closed and can no longer be opened.").format(
				customer.organization, customer.site_url
			),
			_("If this is a mistake or you need a copy of your data, please reply to this email soon."),
		],
	)


def are_on() -> bool:
	return bool(frappe.db.get_single_value("Owner Panel Settings", "email_customers")) and can_send()


def can_send() -> bool:
	from erpnext.owner_panel.provisioning import can_send_email

	return can_send_email()


def send_about_site(customer, **email) -> None:
	if are_on():
		send(customer, **email)


def send_if_possible(customer, **email) -> None:
	if can_send():
		send(customer, **email)


def send(customer, subject: str, lines: list[str], button=None, note: str | None = None, now=False) -> None:
	support = find_email(frappe.db.get_single_value("Owner Panel Settings", "support_contact"))
	frappe.sendmail(
		recipients=[customer.email],
		reply_to=support,
		subject=subject,
		template="customer_site",
		args={
			"title": subject,
			"contact_name": customer.contact_name,
			"lines": lines,
			"button": button,
			"note": note,
			"support_email": support,
			"company": COMPANY,
			"links": get_legal_links(),
		},
		with_container=True,
		# the look of the emails about passwords
		wrapper="templates/emails/auth_email.html",
		add_unsubscribe_link=0,
		now=now,
	)


def show_date(date) -> str:
	return format_date(date, "d MMMM yyyy")
