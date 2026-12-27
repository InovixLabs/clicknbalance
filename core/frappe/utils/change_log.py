# Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

import json
import os
import subprocess  # nosec
from contextlib import suppress

from semantic_version import Version

import frappe
from frappe import safe_decode
from frappe.utils import cint, cstr


def get_change_log(user=None):
	if not user:
		user = frappe.session.user

	if not frappe.is_setup_complete():
		return []

	last_known_versions = frappe._dict(
		json.loads(frappe.db.get_value("User", user, "last_known_versions") or "{}")
	)
	current_versions = get_app_versions()

	if not last_known_versions:
		update_last_known_versions()
		return []

	change_log = []

	def set_in_change_log(app, opts, change_log):
		from_version = last_known_versions.get(app, {}).get("version") or "0.0.1"
		to_version = opts["version"]

		if from_version != to_version:
			app_change_log = get_change_log_for_app(app, from_version=from_version, to_version=to_version)

			if app_change_log:
				change_log.append(
					{
						"title": opts["title"],
						"description": opts["description"],
						"version": to_version,
						"change_log": app_change_log,
					}
				)

	for app, opts in current_versions.items():
		if app != "frappe":
			set_in_change_log(app, opts, change_log)

	if "frappe" in current_versions:
		set_in_change_log("frappe", current_versions["frappe"], change_log)

	return change_log


def get_change_log_for_app(app, from_version, to_version):
	change_log_folder = os.path.join(frappe.get_app_path(app), "change_log")
	if not os.path.exists(change_log_folder):
		return

	from_version = Version(from_version)
	to_version = Version(to_version)
	# remove pre-release part
	to_version.prerelease = None

	major_version_folders = [f"v{i}" for i in range(from_version.major, to_version.major + 1)]
	app_change_log = []

	for folder in os.listdir(change_log_folder):
		if folder in major_version_folders:
			for file in os.listdir(os.path.join(change_log_folder, folder)):
				version = Version(os.path.splitext(file)[0][1:].replace("_", "."))

				if from_version < version <= to_version:
					file_path = os.path.join(change_log_folder, folder, file)
					content = frappe.read_file(file_path)
					app_change_log.append([version, content])

	app_change_log = sorted(app_change_log, key=lambda d: d[0], reverse=True)

	# convert version to string and send
	return [[cstr(d[0]), d[1]] for d in app_change_log]


@frappe.whitelist(methods=["POST"])
def update_last_known_versions():
	with suppress(frappe.QueryDeadlockError):
		frappe.db.set_value(
			"User",
			frappe.session.user,
			"last_known_versions",
			json.dumps(get_app_versions()),
			update_modified=False,
		)


@frappe.whitelist(methods=["GET", "POST"])
def get_versions(include_disabled: bool = False):
	frappe.permissions.validate_desk_user()
	return get_app_versions(include_disabled)


def get_app_versions(include_disabled: bool = False):
	"""Get versions of apps active on this site.

	:param include_disabled: Also return apps that are installed but disabled.

	Example:

	        {
	                "frappe": {
	                        "title": "ClickNBalance Core",
	                        "version": "5.0.0"
	                }
	        }"""
	versions = {}
	apps = (
		frappe.get_installed_apps(_ensure_on_bench=True)
		if cint(include_disabled)
		else frappe.get_active_apps(_ensure_on_bench=True)
	)
	for app in apps:
		app_hooks = frappe.get_hooks(app_name=app)
		app_color = app_hooks.get("app_color")

		# Prefer add_to_apps_screen logo, then app_logo_url — no frappe fallback
		logo = None
		apps_screen = app_hooks.get("add_to_apps_screen")
		if apps_screen and apps_screen[0].get("logo"):
			logo = apps_screen[0]["logo"]
		elif app_hooks.get("app_logo_url"):
			logo = app_hooks["app_logo_url"][0]

		versions[app] = {
			"title": app_hooks.get("app_title")[0],
			"description": app_hooks.get("app_description")[0],
			"branch": get_app_branch(app),
			"color": app_color[0] if app_color else None,
			"logo": logo,
		}

		if versions[app]["branch"] != "master":
			branch_version = app_hooks.get("{}_version".format(versions[app]["branch"]))
			if branch_version:
				versions[app]["branch_version"] = branch_version[0] + f" ({get_app_last_commit_ref(app)})"

		try:
			versions[app]["version"] = frappe.get_attr(app + ".__version__")
		except AttributeError:
			versions[app]["version"] = "0.0.1"

	return versions


def get_app_branch(app):
	"""Return branch of an app."""
	try:
		with open(os.devnull, "wb") as null_stream:
			result = subprocess.check_output(
				["git", "-C", f"../apps/{app}", "rev-parse", "--abbrev-ref", "HEAD"],
				shell=False,
				stdin=null_stream,
				stderr=null_stream,
			)
		result = safe_decode(result)
		result = result.strip()
		return result
	except Exception:
		return ""


def get_app_last_commit_ref(app):
	try:
		with open(os.devnull, "wb") as null_stream:
			result = subprocess.check_output(
				["git", "-C", f"../apps/{app}", "rev-parse", "--short=7", "HEAD"],
				shell=False,
				stdin=null_stream,
				stderr=null_stream,
			)
		result = safe_decode(result)
		result = result.strip()
		return result
	except Exception:
		return ""


def parse_github_url(remote_url: str) -> tuple[str, str] | tuple[None, None]:
	"""Parse the remote URL to get the owner and repo name."""
	import re

	if not remote_url:
		raise ValueError("Remote URL cannot be empty")

	pattern = r"github\.com[:/](.+)\/([^\.]+)"
	match = re.search(pattern, remote_url)

	return (match[1], match[2]) if match else (None, None)


def get_source_url(app: str) -> str | None:
	"""Get the remote URL of the app."""
	pyproject = get_pyproject(app)
	if not pyproject:
		return
	if remote_url := pyproject.get("project", {}).get("urls", {}).get("Repository"):
		return remote_url.rstrip("/")


def get_pyproject(app: str) -> dict | None:
	from tomllib import load

	pyproject_path = frappe.get_app_path(app, "..", "pyproject.toml")

	if not os.path.exists(pyproject_path):
		return None

	with open(pyproject_path, "rb") as f:
		return load(f)
