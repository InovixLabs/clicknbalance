#!/bin/bash
# Puts ClickNBalance Core (the folder core/ of this repository) into a bench.
#
#   tools/core.sh init <new bench> [options of "bench init"]   make a bench with it
#   tools/core.sh update <bench>                               bring a bench to the version in this repository
#
# A bench needs the framework as a real folder, apps/frappe, so this copies it. Change the framework here in
# core/, never in the bench: the next update overwrites the copy.
set -euo pipefail

CORE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../core" && pwd)"

usage() {
	sed -n '2,8s/^# \{0,1\}//p' "${BASH_SOURCE[0]}" >&2
	exit 1
}

# what installing and building add to the copy stays there
copy_core() {
	rsync -a --delete \
		--exclude /.git --exclude node_modules --exclude dist --exclude __pycache__ --exclude '*.egg-info' \
		--exclude /frappe/public/node_modules --exclude /frappe/public/studio --exclude /frappe/public/app_builds \
		"$CORE/" "$1/"
}

# bench works only with apps that are Git repositories. This one has no remote: updates come from core/.
commit_copy() {
	[ -e "$1/.git" ] || git -C "$1" init --quiet --initial-branch develop
	git -C "$1" add --all
	git -C "$1" -c user.name=core -c user.email=core@localhost -c commit.gpgsign=false \
		commit --quiet --no-verify --allow-empty --message "ClickNBalance Core"
}

init() {
	local bench="$1"
	shift
	WORK="$(mktemp -d)"
	trap 'rm -rf "$WORK"' EXIT
	copy_core "$WORK/frappe"
	commit_copy "$WORK/frappe"
	bench init --frappe-path "$WORK/frappe" --frappe-branch develop "$@" "$bench"
	git -C "$bench/apps/frappe" remote | while read -r remote; do
		git -C "$bench/apps/frappe" remote remove "$remote"
	done
}

update() {
	local bench app old
	bench="$(cd "$1" && pwd)"
	app="$bench/apps/frappe"
	old="$bench/frappe-before-core"
	[ -f "$bench/sites/apps.txt" ] || { echo "$bench is not a bench." >&2; exit 1; }
	if [ -e "$app" ] && [ ! -e "$app/frappe/branding.py" ]; then
		# a copy from before the framework was part of this repository
		[ ! -e "$old" ] || { echo "$old exists already. Move it away first." >&2; exit 1; }
		mv "$app" "$old"
		echo "The framework used so far is now in $old"
	fi
	mkdir -p "$app"
	copy_core "$app"
	commit_copy "$app"
	(cd "$bench" && bench setup requirements frappe)
}

[ $# -ge 2 ] || usage
command="$1"
shift
case "$command" in
	init | update) "$command" "$@" ;;
	*) usage ;;
esac
