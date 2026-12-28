# Maintaining ClickNBalance

For whoever continues this work: what is where, which old names are still there and why, and how to change, test, update
and publish. Read this first, then `CLAUDE.md` (how the application is built) and `core/AGENTS.md` (how to work on the
framework).

- [How it fits together](#how-it-fits-together)
- [Where to find things](#where-to-find-things)
- [Names](#names)
- [What keeps an old name, and why](#what-keeps-an-old-name-and-why)
- [What the system still fetches from outside](#what-the-system-still-fetches-from-outside)
- [Working on it](#working-on-it)
- [Taking over a fix from ERPNext or Frappe by hand](#taking-over-a-fix-from-erpnext-or-frappe-by-hand)
- [Publishing](#publishing)
- [Rules](#rules)

## How it fits together

```
this repository
├── erpnext/          the application: accounts, stock, sales, HR ...          app "erpnext"
├── core/             ClickNBalance Core, the framework                         app "frappe"
│   ├── frappe/               its code
│   ├── clicknbalance_core/   its new name in Python, leads to the same code
│   ├── flow/ studio/ ui/     assistant, page builder, interface components
│   └── libraries/            libraries that came from Frappe's repositories
├── banking/ employee_app/ roster/ islands/    screens with their own front end, built into erpnext/public
├── tools/            put Core into an installation
└── deploy/           the server
```

An installation ("bench") is a folder with `apps/`, `sites/` and `env/`. It needs both apps side by side, as
`apps/frappe` and `apps/erpnext`. `tools/core.sh` copies `core/` to `apps/frappe`. **Change the framework in `core/`,
never in the bench**: the next `tools/core.sh update` overwrites the copy.

Core is based on the Frappe Framework, commit `53b4eee6f8fe47d4ab9cbc5e840e1c2ac3057ed6` (10 December 2026). There is
one commit in this repository with that code unchanged, `aae6268577`, so `git diff aae6268577: HEAD:core` shows exactly
what we did.

## Where to find things

| I want to change ... | Look at |
| --- | --- |
| Product name, company, support address, repository address | `core/frappe/branding.py` |
| Settings that carry the name on every site (login title, logo, sender ...) | `erpnext/setup/branding.py`, applied on install and on every migrate |
| Logos | `erpnext/public/images/clicknbalance-*`, `core/frappe/public/images/clicknbalance-*` |
| A text of the framework | where it is written in `core/`, then the translation files, see [Texts](#texts) |
| The menu and its sections | `erpnext/setup/default_menu.py`, `erpnext/*/sidebar/` |
| Which modules are on | `erpnext/setup/module_switches.py`, `business_types.py`, DocType Module Settings |
| Approval steps | `erpnext/setup/approvals.py`, DocType Approval Rule |
| VAT, tax and payroll of Bangladesh | `erpnext/regional/bangladesh/` |
| Who sees Studio, Flow, the AI assistant and the framework's own screens | `erpnext/setup/developer_tools.py` |
| Who gets the reply to an email | `erpnext/setup/email_replies.py` |
| Customer sign-up, sites and plans | `erpnext/owner_panel/`, limits in `erpnext/setup/site_plan.py` |
| Terms, privacy, security and legal pages | `erpnext/www/`, texts in Owner Panel Settings |
| Library versions of the framework | `core/pyproject.toml`, `core/package.json`, `core/libraries/` |
| Changes to existing data | `erpnext/patches.txt`, `core/frappe/patches.txt` |
| Automatic checks at GitHub | `.github/workflows/`, `.github/helper/` |
| The server | `deploy/` |

## Names

| Name | Use it for |
| --- | --- |
| ClickNBalance | the product, everything people see |
| ClickNBalance Core | the framework, in documents and for developers |
| InovixLabs | the company |
| `clicknbalance_core` | the framework in new Python code |
| `frappe`, `erpnext` | the internal names: folders, packages, app names, existing code |

`clicknbalance_core` is a second name, not a copy. `from clicknbalance_core.utils import cint` gives the same function as
`from frappe.utils import cint`, in the same module, with the same state. Use either; do not rewrite existing code only
for the name. It is a name for imports only: in hooks, scheduled jobs and `/api/method/` addresses write `frappe...`,
because there the first word is the name of the installed app.

## What keeps an old name, and why

The old names below were left on purpose. Renaming them would break existing sites, their data or other apps, or would
take away a notice that the license asks for. People who use the product do not see them.

| What | Where | Why it stays |
| --- | --- | --- |
| `frappe` and `erpnext` as package and app names | folders, imports, `apps.txt`, `hooks.py` | More than 100,000 places in the code. Every site stores them in its database (installed apps, module owners, scheduled jobs, fixtures, patches that ran). Insights, POS Awesome and other add-ons import `frappe`. The `bench` command expects `apps/frappe`. |
| Files and lines of the server in an error (`apps/frappe/...`) | error answers | Only Administrator, programs that sign in with a key, and sites with `developer_tools` get them (`is_full_traceback_allowed` in `core/frappe/utils/response.py`). Others get the kind of error and its message; the full text of a server error is in the Error Log |
| `frappe` in JavaScript, `/assets/frappe/`, `/api/method/frappe...` | screens, scripts saved on sites | Customer scripts, add-ons, open browser tabs and connected programs use them |
| `X-Frappe-*` headers, `Frappe-Authorization-Source` | requests, webhooks, nginx | Agreed names between server, browser, add-ons and connected programs |
| The first line of a backup ("Backup generated by Frappe", "Partial Backup of Frappe Site") | `core/frappe/utils/backups.py` | Restoring checks it. Older backups could not be restored |
| Stored choices "Frappe UI" (page type), "Frappe Mail" (email service), "Frappe" (social login) | DocType options | They are values in existing records. The screen shows "Island", "Mail API" and "ClickNBalance", from `erpnext/translations/en.csv`, `bn.csv` and `core/frappe/locale/*.po` |
| Record names such as "Frappe CRM Allowed User" | DocTypes | They are table names. The label on the screen is another one |
| Old patches | `*/patches/` | They have run already, or must do exactly what they did then |
| File names of images, classes and scripts with `frappe` or `erpnext` | everywhere | Add-ons and saved pages point to them. The pictures in them are ours |
| `[tool.frappe...]` in `pyproject.toml`, `frappe-dependencies` | project files | `bench` reads these keys |
| Unused names kept for add-ons: `frappe.utils.frappecloud`, `frappe.integrations.frappe_providers.frappecloud_billing`, `frappe.utils.telemetry`, and the empty screen parts `SignupBanner` and `TrialBanner` | `core/` | They do nothing and connect to nothing, but add-ons import them |
| Copyright lines, `LICENSE`, `license.txt`, `attributions.md`, the page `/legal-notices` | everywhere | The licenses (GPL v3 and MIT) require them. **Never remove these** |
| Comments with links to old discussions, examples in docstrings | code | They explain the code and are not used by it |

Two tests fail when an old name or address comes back where it does not belong: `erpnext/tests/test_branding.py` and
`core/frappe/tests/test_independence.py`.

## What the system still fetches from outside

A running site connects to nothing of Frappe. While an installation is **built**, these published packages are
downloaded from the public registries at a fixed version, like all other libraries:

| Package | From | For |
| --- | --- | --- |
| `frappe-bench` | PyPI | the `bench` command |
| `frappe-ui` 1.1.0, 1.0.0 and 0.1.105 | npm | `islands/`, Studio, Flow, `employee_app/`, `roster/` |
| `frappe-charts`, `frappe-datatable`, `frappe-gantt`, `frappe-react-sdk` | npm | charts, tables, the Gantt view, `banking/` |

A published version cannot change afterwards. If one should ever disappear, put it in `core/libraries/` like the others.

The optional add-ons for online payments (`payments`) and loans (`lending`) are apps by Frappe. ClickNBalance works
without them.

## Working on it

### Set up

See the README. If `apps/erpnext` in your bench is a link to this repository, as on the first development Mac, two more
things are needed, because the builds look for their neighbours next to the real folder:

- a link `frappe` beside this repository, to the bench's `apps/frappe`
- `export FRAPPE_BENCH_PATH=<bench> FRAPPE_BENCH_ROOT=<bench>` before `bench build`

### After a change

| Changed | Run |
| --- | --- |
| anything in `core/` | `tools/core.sh update <bench>` first |
| DocType JSON, patches, hooks | `bench --site <site> migrate`, and restart the server after changing hooks |
| JavaScript, Vue, CSS | `bench build --app erpnext` or `bench build --app frappe` |
| library versions of `core/` | `tools/core.sh update <bench>`, it installs them |

`bench build` changes `islands/yarn.lock`. Undo that with `git checkout -- islands/yarn.lock`.

### Tests

Use a site of its own, never one with real data: the tests write to it.

```sh
bench setup requirements --dev
bench new-site test.localhost --install-app erpnext
bench --site test.localhost set-config allow_tests true
bench --site test.localhost run-tests --lightmode --module erpnext.tests.bootstrap_test_data   # once
bench --site test.localhost run-tests --lightmode --module erpnext.tests.test_branding
bench --site test.localhost run-tests --module frappe.tests.test_independence
bench --site test.localhost run-tests --module frappe.tests.test_core_name
```

- The application's test data expects that a new user's ID is the email address. For a test installation only, add
  `email_as_user_id_in_tests = True` to `erpnext/hooks.py`; do not commit it.
- 42 payment request tests need the `payments` app and fail without it. They did so in the original as well. The checks
  at GitHub install it when the variable `PAYMENTS_APP_URL` is set.
- The framework has about 4,300 tests of its own. Run them on a new site that has only the framework installed, with
  `bench --site <site> run-parallel-tests --app frappe`. They write more freely, so a second run on the same site can
  fail where the first did not. They need the server running for that site (`bench use <site>`, `bench start`), the
  site's name in `/etc/hosts`, and for email a server on port 2525 that accepts everything, with `mail_server`,
  `mail_port`, `mail_login`, `mail_password` and `auto_email_id` in the site's `site_config.json`.
- On 27 December 2026 the tests of this framework gave the same results as those of the original at commit `53b4eee6f8`
  on the same machine, apart from the tests of what was removed.

### Texts

1. Change the text where it is written, in `core/` or `erpnext/`.
2. If the English text itself changed, change the same `msgid` in `*/locale/*.po`, or its translations are lost.
3. `bench generate-pot-file --app frappe` (or `erpnext`) writes the list of all texts, `main.pot`.

`erpnext/translations/en.csv` is only for stored values that need another word on the screen.

## Taking over a fix from ERPNext or Frappe by hand

Nothing arrives by itself any more. **That includes security fixes**: someone has to look at the published advisories of
ERPNext, Frappe and Frappe HR from time to time (once a month is a good habit, and at once for a serious one), because
Core shares most of its code with them.

For one fix, which is the normal case:

```sh
git fetch --depth 2 https://github.com/frappe/frappe <commit>
git diff FETCH_HEAD~ FETCH_HEAD | git apply --3way --directory=core
```

For the application, do the same with `https://github.com/frappe/erpnext` and without `--directory`. HR and payroll
moved into `erpnext/`, so apply those by hand. Read the change before you apply it, check that it brings no text or
address of theirs (the two tests above help), test it, and write in the commit message where it came from.

A complete newer version of the framework is a project of its own: `git subtree merge --prefix=core <commit>` on a
branch, solve the conflicts, then everything under [Tests](#tests), on a copy of a real site.

## Publishing

`develop` is the version that customers get. **Every push to any branch at GitHub rebuilds the online site**, see
`deploy/README.md`. So:

1. Test on a copy of the data: `bench --site <site> backup --with-files`, restore it on a test site, migrate, build, look
   at the screens.
2. Back up the online site.
3. Push `develop`.
4. After the rebuild, open the site, sign in, open one invoice and one report.

## Rules

- What a customer sees says ClickNBalance, also in emails, PDFs, error messages and help.
- Emails from a customer to their own customers never carry the support address of InovixLabs.
- Settings of a site are only changed while they are empty or still have a value we shipped.
- New files get `Copyright (c) 2026, InovixLabs`. Existing copyright lines stay as they are.
- This repository is public. No customer documents, passwords or server addresses in it.
- Commit titles follow Conventional Commits (`feat: ...`, `fix: ...`).
- When you change what this file describes, change this file, and add larger changes to [CHANGES.md](CHANGES.md).
