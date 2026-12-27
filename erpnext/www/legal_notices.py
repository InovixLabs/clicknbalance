from erpnext.setup.branding import COMPANY, SOURCE_URL, SUPPORT_EMAIL


def get_context(context):
	context.update({"company": COMPANY, "support_email": SUPPORT_EMAIL, "source_url": SOURCE_URL})
	context.no_breadcrumbs = True
	return context
