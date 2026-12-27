# Copyright (c) 2026, InovixLabs
# License: MIT. See LICENSE

"""`clicknbalance_core` is ClickNBalance's own name for the framework, for new code.

It is not a copy: `clicknbalance_core.utils` is the module `frappe.utils`, whichever name is imported first. The old
name has to keep working, because sites, their data and other apps use it (see MAINTAINING.md).
"""

import sys
from importlib import import_module
from importlib.abc import Loader, MetaPathFinder
from importlib.machinery import ModuleSpec

import frappe

NAME = __name__


class CoreModules(MetaPathFinder, Loader):
	def find_spec(self, fullname, path=None, target=None):
		if fullname.startswith(f"{NAME}."):
			return ModuleSpec(fullname, self)

	def create_module(self, spec):
		module = import_module("frappe" + spec.name.removeprefix(NAME))
		spec.loader_state = module.__spec__
		return module

	def exec_module(self, module):
		# the import system has just written the second name into the module, which has run already
		module.__spec__ = module.__spec__.loader_state


sys.meta_path.insert(0, CoreModules())
sys.modules[NAME] = frappe
