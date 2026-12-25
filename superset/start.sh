#!/bin/sh
# This script starts the dashboard's Superset, then serves it. Every step is safe to run
# again, so a restart, or the next quarter's run, gives the same dashboard,
# updated in place.
set -eu

# Superset signs logins with this key and encrypts the database password it
# keeps, so the key has to last as long as Superset's own records do. I make a
# random one on the first start and keep it in the same volume, so no key sits
# in the repo. Assumption: only this container reads the volume. On a real
# server the key would come from the server's secret store, through
# SUPERSET_SECRET_KEY.
if [ -z "${SUPERSET_SECRET_KEY:-}" ]; then
    key_file=/app/superset_home/secret_key
    if [ ! -s "$key_file" ]; then
        (umask 077 && python -c "import secrets; print(secrets.token_urlsafe(48))" >"$key_file")
    fi
    SUPERSET_SECRET_KEY=$(cat "$key_file")
    export SUPERSET_SECRET_KEY
fi

: "${MNH_SUPERSET_ADMIN:=admin}"
: "${MNH_SUPERSET_PASSWORD:?Set MNH_SUPERSET_PASSWORD (the compose file does).}"
export MNH_SUPERSET_ADMIN

superset db upgrade
# On a later start the admin is there already: Superset says so and goes on.
# The password is then set from MNH_SUPERSET_PASSWORD on every start, so
# changing it there is enough.
superset fab create-admin --username "$MNH_SUPERSET_ADMIN" --password "$MNH_SUPERSET_PASSWORD" \
    --firstname Dashboard --lastname Admin --email admin@example.org
superset fab reset-password --username "$MNH_SUPERSET_ADMIN" --password "$MNH_SUPERSET_PASSWORD"
superset init
python /app/mnh/build_dashboard.py

exec /app/docker/entrypoints/run-server.sh
