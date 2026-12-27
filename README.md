<div align="center">
	<img src="./erpnext/public/images/clicknbalance-logo.svg" alt="ClickNBalance" height="60px"/>
	<p>Accounting, stock, selling, buying, manufacturing and projects in one place.</p>
</div>

## ClickNBalance

ClickNBalance is an ERP system to help you run your business: invoices, payments, stock, orders, production and projects,
all on one set of books.

### Key Features

- **Accounting**: Record transactions, manage cash flow, reconcile your bank and produce financial reports.
- **Order Management**: Track inventory, replenish stock, and manage sales orders, customers, suppliers and deliveries.
- **Manufacturing**: Bills of materials, work orders, material consumption, capacity planning and subcontracting.
- **Asset Management**: Fixed assets from purchase to disposal, with depreciation and maintenance.
- **Projects**: Tasks, timesheets, budgets and profitability per project.

### Under the Hood

This repository holds the whole system. Nothing has to be fetched from another repository of ours or of others.

| Folder | What it is |
| --- | --- |
| [`erpnext/`](erpnext) | The business application. The Python package and app are named `erpnext`; that name is internal and never shown to users. |
| [`core/`](core) | ClickNBalance Core, the web framework the application runs on. New code can import it as `clicknbalance_core`; its older internal name is `frappe`. |
| [`banking/`](banking), [`employee_app/`](employee_app), [`roster/`](roster), [`islands/`](islands) | Screens with a front end of their own |
| [`tools/`](tools) | Puts Core into a development or server installation |
| [`deploy/`](deploy) | The files of the server: Dockerfile, compose file and instructions |

[MAINTAINING.md](MAINTAINING.md) explains how it fits together, where to find things and how to update it.
[CHANGES.md](CHANGES.md) lists what differs from the software it is based on.

## Development Setup

You need Python 3.14, Node 24, Yarn 1, MariaDB 10.6 to 11.8, Redis, and the `bench` command (`pip install frappe-bench`).

1. Get the code and make a bench, the folder an installation lives in, with Core in it:
   ```sh
   git clone https://github.com/InovixLabs/clicknbalance.git
   clicknbalance/tools/core.sh init my-bench
   ```

2. Add the application and start:
   ```sh
   cd my-bench
   bench get-app erpnext ../clicknbalance
   bench start
   ```

3. In another terminal, create a site in the same bench:
   ```sh
   bench new-site clicknbalance.localhost --install-app erpnext
   ```

4. Open `http://clicknbalance.localhost:8000/desk` in your browser.

After pulling changes, run `tools/core.sh update <bench>` if `core/` changed, `bench --site <site> migrate` for changes to
DocType JSON, patches or hooks, and `bench build` for front-end changes.

## Security

Please report security issues to support@inovixlabs.com. See [SECURITY.md](SECURITY.md).

## License

ClickNBalance is free software, licensed under the GNU General Public License v3. See [license.txt](license.txt).
It is made by InovixLabs and based on ERPNext and Frappe HR, copyright Frappe Technologies Pvt. Ltd. and contributors,
which are published under the same license. ClickNBalance Core is based on the Frappe Framework, copyright Frappe
Technologies Pvt. Ltd., and stays under the MIT License, see [core/LICENSE](core/LICENSE). Other software included here is
listed in [attributions.md](attributions.md) and [core/attributions.md](core/attributions.md).
