# Studio

The visual app builder of ClickNBalance Core.

### Current Features

- Drag & drop layout builder with frappe-ui components
- Wire data sources of the framework in the app using minimum configurations
- Edit props and slots for any component with the powerful editor
- Faster layout creation with form and CRUD utilities
- Write page scripts (mirroring vue <script setup>) to add reactive state, computed values, watchers & handlers, usable across props, styles and events
- Use custom Vue components from the studio folder of your app in your bench
- Export apps to your app's source and build them for production, served by Studio at their own route

## Installation

Studio is part of ClickNBalance Core. There is nothing to install: every site on a bench has it.

### Local Setup

1. Set up a bench, see the [README](../../../README.md). The editor build needs Node `>=24`.
2. In the frappe-bench directory, run `bench start` and keep it running. `bench build` builds the editor along with the framework's other assets.
3. Open the site as a user with write access to Studio App and Studio Page (Administrator, say):

	```bash
	bench new-site studio.localhost
	bench browse studio.localhost --user Administrator
	```
4. Access the studio page at `studio.localhost:8000/studio` in your web browser, or through *Studio* in the desk's Build sidebar.

**For Frontend Development & Exported Apps**

You need this setup to work on Studio's frontend, and to build standard (exported) apps, whose pages and scripts live in your app's `studio` folder — the editor loads them off disk through the vite dev server.

1. Enable developer mode, allow the dev server's requests, and install dev dependencies:
	```bash
	bench set-config -g developer_mode 1
	bench --site studio.localhost set-config ignore_csrf 1
	bench setup requirements --dev
	```

2. Open a new terminal session and run the following commands (in developer mode, `bench watch` starts the same dev server beside frappe's asset watcher, so this step is optional):
	```bash
	cd frappe-bench/apps/frappe/studio/frontend
	yarn install
	yarn dev --host
	```

3. Now, you can access the site on vite dev server at `http://studio.localhost:8080` (the port shifts along with your bench's `webserver_port`)
4. In one more terminal session, you can start the watcher and keep it running alongside `bench start`:
	```bash
	bench --site studio.localhost watch-studio
	```

It watches the `studio` folder of every installed app and imports changed app/page/component JSON into the database, so apps edited on disk (by hand, the CLI or an AI agent) show up in the editor without a `bench migrate`. Deletions are not synchronized, so remove the corresponding database record separately. Page scripts don't need it — vite hot-reloads the `.ts` files straight off disk.

**Note:** Exported apps can only be edited on a local setup with the dev server running. On a production site they only run, they can't be edited. We will be adding customization support for standard apps soon.

**Note:** The editor's code lives in `frappe-bench/apps/frappe/studio/frontend`; the Python side (DocTypes, API, build, sync, AI) is the `frappe.studio` package in `frappe-bench/apps/frappe/frappe/studio`. Like any other app, frappe keeps its exported Studio apps as subfolders of `studio/`; a subfolder counts as an app only when it holds `<folder>/<folder>.json`.

### Bench Commands

```bash
bench build-studio-app <app-name>   # build an app for production
bench --site <site-name> watch-studio # long running watcher to sync app/page/component JSON edited in files to DB
```

### Migration Guides

Upgrading a site that already has Studio apps:

- [A database app's page scripts become modules](docs/migrate-custom-db-apps-to-modules.md)
- [An exported app's pages and components move to frappe-ui v1](docs/migrate-exported-studio-apps-to-frappe-ui-v1.md)
- [An exported app's global components become app components](docs/migrate-global-components-to-app-components.md)

### Using with AI agents

[skills/studio-app-building](../../skills/studio-app-building/SKILL.md) teaches a coding agent how to build and edit Studio apps: block trees, data bindings, page scripts, routing and design.
