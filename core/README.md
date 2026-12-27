# ClickNBalance Core

The web framework that [ClickNBalance](../README.md) runs on: a Python server, the desk interface in JavaScript and Vue,
and MariaDB as its database. It gives the application its documents and forms, users and permissions, reports, print
formats, workflows, background jobs, email, a REST API, the page builder Studio and the assistant Flow.

It is part of the ClickNBalance repository and is developed there. How to install, change, test and update it is in
[MAINTAINING.md](../MAINTAINING.md).

| Folder | What it is |
| --- | --- |
| [`frappe/`](frappe) | The framework itself. `frappe` is its internal name, which sites, data and add-ons use |
| [`clicknbalance_core/`](clicknbalance_core) | Its name for new Python code, which leads to the same modules |
| [`frappe/branding.py`](frappe/branding.py) | Names and addresses of the product |
| [`flow/`](flow), [`studio/`](studio) | The assistant and the page builder |
| [`ui/`](ui), [`island-toolchain/`](island-toolchain), [`esbuild/`](esbuild) | Interface components, and how the screens are built |
| [`realtime/`](realtime) | Live updates in the browser |
| [`libraries/`](libraries) | Libraries that are part of this repository, with their own licenses |
| [`hooks.md`](hooks.md) | How an app connects to the framework |

## License

MIT, see [LICENSE](LICENSE). ClickNBalance Core is made by InovixLabs and based on the Frappe Framework, Copyright (c)
2016-2021 Frappe Technologies Pvt. Ltd. [CHANGES.md](../CHANGES.md) says what changed, [attributions.md](attributions.md)
lists the other software in it.
