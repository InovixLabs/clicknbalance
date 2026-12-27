# Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
# GPL v3 License. See license.txt

import click


def call_command(cmd, context):
	return click.Context(cmd, obj=context).forward(cmd)


@click.command("setup-owner-panel")
@click.option("--domain", required=True, help="Customer sites are created under it, such as example.com")
@click.option("--db-root-username", default="root", show_default=True, help="Account that may create databases")
@click.option("--db-root-password", prompt=True, hide_input=True, help="Password of that account")
@click.option("--db-user-scope", help="Host the database users of new sites sign in from, such as %")
@click.option("--country", help="Country chosen first on the sign-up page")
@click.option("--port", type=int, default=0, help="Port in the addresses, for a trial on your own computer")
@click.option("--http", is_flag=True, help="Use http addresses, for a trial on your own computer")
@click.pass_context
def setup_owner_panel(context, domain, db_root_username, db_root_password, db_user_scope, country, port, http):
	"""Make a site the owner's site, where organizations sign up and their sites are managed."""
	import frappe
	from frappe.commands import get_site
	from frappe.installer import update_site_config

	site = get_site(context.obj)
	frappe.init(site)
	frappe.connect()
	try:
		if frappe.conf.get("site_plan"):
			raise click.ClickException(f"{site} is the site of a customer.")
		if country and not frappe.db.exists("Country", country):
			raise click.ClickException(f"There is no country named {country}.")
		update_site_config("is_owner_site", 1)
		update_site_config("owner_panel_db_username", db_root_username)
		update_site_config("owner_panel_db_password", db_root_password)
		update_site_config("owner_panel_db_user_scope", db_user_scope or "None")

		from erpnext.owner_panel.setup import finish_first_setup, make_owner_site

		make_owner_site(domain, use_https=not http, port=port, country=country)
		finish_first_setup(country)
		frappe.db.commit()
	finally:
		frappe.destroy()
	click.secho(f"{site} is now the owner's site. Sign-up page: /signup", fg="green")


commands = [setup_owner_panel]
