// Runs before every build of this app. The app only works with the framework from core/: with another one the site
// would stop at the next start, so the build has to fail before that.
import { existsSync } from "node:fs";

const core = new URL("../../frappe/frappe/branding.py", import.meta.url);

if (!existsSync(core)) {
	console.error(
		"The folder 'frappe' next to this app is not ClickNBalance Core. Put it there with: tools/core.sh update <bench>"
	);
	process.exit(1);
}
