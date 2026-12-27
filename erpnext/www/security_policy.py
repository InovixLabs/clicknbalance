from erpnext.setup.branding import COMPANY, SUPPORT_EMAIL


def get_context(context):
	context.update({"company": COMPANY, "support_email": SUPPORT_EMAIL})
	context.no_breadcrumbs = True
	return context
