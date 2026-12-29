from erpnext.setup.company_access import set_up


def execute():
	"""Nobody loses anything: a site with one company goes on as before, and one with several stays as it is."""
	set_up()
