# Changes

ClickNBalance is based on the software below. InovixLabs has changed it since December 2026, and this file says how, as
section 5(a) of the GNU General Public License asks. The full history is in Git: `git log 917f6d819f..`.

| Based on | Version | License | Where |
| --- | --- | --- | --- |
| ERPNext, Copyright Frappe Technologies Pvt. Ltd. and contributors | 17.0.0-dev, commit `917f6d819f` of 27 November 2026 | GPL v3 | everything outside `core/` |
| Frappe HR, Copyright Frappe Technologies Pvt. Ltd. and contributors | 17.0.0-dev, commit `cbc5ddd926` | GPL v3 | HR and payroll in `erpnext/`, `employee_app/`, `roster/` |
| Frappe Framework, Copyright Frappe Technologies Pvt. Ltd. | 17.0.0-dev, commit `53b4eee6f8` of 10 December 2026 | MIT | `core/` |
| frappe-ui, pypika and gunicorn, with the changes Frappe made to the last two | see `core/libraries/` | MIT, Apache 2.0, MIT | `core/libraries/` |

## What InovixLabs changed

### December 2026

**Application**

- Product name, logos and texts are ClickNBalance's. Help links to other companies are gone.
- HR and payroll are part of the application, no longer an app of their own. Usage tracking and hosted subscriptions were
  removed from it.
- Bangladesh: VAT and tax setup, Mushak forms, payroll and income tax.
- Menu of twelve sections, Module Settings, business types, approval rules, import of accounts from Excel.
- Payments, orders and credit limits stay right when several people save at the same moment.
- Three kinds of users: the administrator, the owner of a company and its staff. Companies on one site are kept apart:
  their owners and staff see and change only what is their own company's. Companies page, My Staff page.
- Optional: a sign-up page, one site for each customer and an owner panel. They work only on the owner's site.
- Emails carry ClickNBalance's name and reach the right people. Pages for terms, privacy, security and legal notices.

**Framework, now ClickNBalance Core**

- Its code is part of this repository, in `core/`. Before, it was a repository of its own.
- Removed: Frappe Cloud hosting, billing and settings, its one-click email sign-in, usage tracking, the check for new
  versions at GitHub, the search in Frappe's documentation, the help links and the list of Frappe's own apps.
- Names, logos, texts and addresses come from `core/frappe/branding.py`.
- The libraries that were fetched from Frappe's repositories are in `core/libraries/`.
- New hooks `start_page`, `child_row_conditions` and `role_recipients`, see `core/hooks.md`.
- `clicknbalance_core` can be used as its name in code. The older name `frappe` keeps working.

**Repository**

- Automatic checks at GitHub work without accounts or repositories of others.
- `tools/core.sh` installs and updates the framework. `deploy/` has the files of the server, which no longer use
  images of others than the official ones of Python, Node, MariaDB and Redis.
