#!/bin/sh
# Make the records directory writable for the "app" user, then run the server as "app".
# Status: NOT run yet (see Dockerfile).
set -eu

RECORDS_DIR="${PRISM_RECORDS_DIR:-/data/records}"

if [ "$(id -u)" = "0" ]; then
    mkdir -p "$RECORDS_DIR"
    chown app:app "$RECORDS_DIR"
    exec setpriv --reuid=app --regid=app --init-groups "$@"
fi

exec "$@"
