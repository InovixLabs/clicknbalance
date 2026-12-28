# syntax=docker/dockerfile:1
# The image of a ClickNBalance server. It needs nothing beside this file: the application, the framework (core/) and
# the nginx settings all come from the repository below. How the server uses it: deploy/README.md
#
# The list of system packages and deploy/nginx/ come from frappe_docker (https://github.com/frappe/frappe_docker),
# MIT License, Copyright (c) 2017 Frappe Technologies Pvt. Ltd.

ARG APP_REPO=https://github.com/InovixLabs/clicknbalance
ARG APP_BRANCH=develop
ARG NODE_VERSION=24
ARG PYTHON_VERSION=3.14
ARG BENCH_VERSION=5.32.0

FROM scratch AS source

# a stage sees the values above only if it names them
ARG APP_REPO
ARG APP_BRANCH

# rebuilt whenever the branch moves
ADD --keep-git-dir=true ${APP_REPO}.git#${APP_BRANCH} /

FROM node:${NODE_VERSION}-trixie-slim AS node

FROM python:${PYTHON_VERSION}-slim-trixie AS base

ARG BENCH_VERSION
ARG WKHTMLTOPDF_VERSION=0.12.6.1-3

RUN useradd -u 1000 -g 0 -d /home/frappe -ms /bin/bash frappe \
  && apt-get update \
  && DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y \
    ca-certificates curl file git gettext-base jq less media-types nginx rsync tzdata-legacy vim \
    chromium-headless-shell libharfbuzz0b libpango-1.0-0 libpangocairo-1.0-0 libpangoft2-1.0-0 \
    gpg libpq-dev mariadb-client postgresql-client restic wait-for-it \
  && deb="wkhtmltox_${WKHTMLTOPDF_VERSION}.bookworm_$(dpkg --print-architecture).deb" \
  && curl -fsSL -o "/tmp/$deb" "https://github.com/wkhtmltopdf/packaging/releases/download/${WKHTMLTOPDF_VERSION}/$deb" \
  && apt-get install --no-install-recommends -y "/tmp/$deb" \
  && rm -rf /tmp/*.deb /var/lib/apt/lists/* /etc/nginx/sites-enabled/default \
  && pip install --no-cache-dir "frappe-bench==${BENCH_VERSION}" \
  # nginx runs without root and logs to the container
  && sed -i '/user www-data/d' /etc/nginx/nginx.conf \
  && ln -sf /dev/stdout /var/log/nginx/access.log \
  && ln -sf /dev/stderr /var/log/nginx/error.log \
  && touch /run/nginx.pid \
  && mkdir -p /etc/nginx/snippets \
  && chgrp -R 0 /home/frappe /etc/nginx /var/log/nginx /var/lib/nginx /run \
  && chmod -R g=u /home/frappe /etc/nginx /var/log/nginx /var/lib/nginx /run

COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
  && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
  && npm install --global yarn@1.22.22 \
  && rm -rf /root/.npm

FROM base AS builder

RUN apt-get update \
  && DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y \
    build-essential cron libbz2-dev libffi-dev liblcms2-dev libldap2-dev libmariadb-dev libsasl2-dev libtiff-dev \
    libwebp-dev pkg-config redis-tools rlwrap tk8.6-dev \
  && rm -rf /var/lib/apt/lists/*

USER frappe

# the framework first: this step is reused as long as core/ has not changed
RUN --mount=type=bind,from=source,source=/core,target=/src/core \
  --mount=type=bind,from=source,source=/tools,target=/src/tools \
  /src/tools/core.sh init /home/frappe/frappe-bench \
    --no-procfile --no-backups --skip-redis-config-generation

RUN --mount=type=bind,from=source,target=/src \
  mkdir /tmp/erpnext \
  && rsync -a --exclude /.git --exclude /core /src/ /tmp/erpnext/ \
  && cd /tmp/erpnext \
  && git init --quiet --initial-branch develop \
  && git add --all \
  && git -c user.name=build -c user.email=build@localhost commit --quiet --message "ClickNBalance" \
  && cd /home/frappe/frappe-bench \
  && bench get-app erpnext /tmp/erpnext \
  && printf '{"clicknbalance":"%s"}\n' "$(git -c safe.directory=/src -C /src rev-parse HEAD)" > app-revisions.json \
  && echo "{}" > sites/common_site_config.json \
  && find apps -mindepth 1 -name .git -prune -exec rm -rf {} + \
  && rm -rf /tmp/erpnext \
  && chmod -R g=u /home/frappe/frappe-bench

FROM base AS backend

COPY --from=source --chmod=755 /deploy/nginx/entrypoint.sh /usr/local/bin/nginx-entrypoint.sh
COPY --from=source /deploy/nginx/site.conf.template /templates/nginx/site.conf.template
COPY --from=source /deploy/nginx/security_headers.conf /etc/nginx/snippets/security_headers.conf

COPY --from=builder --chown=frappe:0 /home/frappe/frappe-bench /home/frappe/frappe-bench

WORKDIR /home/frappe/frappe-bench

# Built assets live in the image, not in the sites volume, so a new image brings new assets.
USER frappe
RUN chmod g=u /home/frappe/frappe-bench \
  && cp -r sites/assets assets \
  && rm -rf sites/assets \
  # runtime folder of the Flow daemon; a volume mounted here gets this owner
  && install -d -m 700 flow-server

VOLUME [ "/home/frappe/frappe-bench/sites", "/home/frappe/frappe-bench/logs" ]

USER root

COPY --chmod=755 <<'SH' /usr/local/bin/entrypoint.sh
#!/bin/bash
set -e
umask 0002
ASSETS_PATH="/home/frappe/frappe-bench/sites/assets"
BAKED_PATH="/home/frappe/frappe-bench/assets"
rm -rf "$ASSETS_PATH"
mkdir -p "$(dirname "$ASSETS_PATH")"
ln -s "$BAKED_PATH" "$ASSETS_PATH"
exec "$@"
SH

COPY --chmod=755 <<'SH' /usr/local/bin/start.sh
#!/bin/bash
set -e
exec /home/frappe/frappe-bench/env/bin/gunicorn \
  --chdir=/home/frappe/frappe-bench/sites \
  --bind=0.0.0.0:8000 \
  --threads="${GUNICORN_THREADS:-4}" \
  --workers="${GUNICORN_WORKERS:-2}" \
  --worker-class=gthread \
  --worker-tmp-dir=/dev/shm \
  --timeout="${GUNICORN_TIMEOUT:-120}" \
  --preload \
  frappe.app:application
SH

USER frappe
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["start.sh"]
