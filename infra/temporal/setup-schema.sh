#!/bin/sh
# Create/upgrade Temporal's Postgres schemas (the namespace is created by temporal-namespace).
# Replaces the deprecated temporalio/auto-setup image. Safe to re-run on every
# `docker compose up`: setup-schema -v 0.0 is skipped once versioning exists and
# update-schema only applies missing versions.
set -eu

# Credentials via env (SQL_USER/SQL_PASSWORD), so the password is not on the command line.
export SQL_USER="${POSTGRES_USER}" SQL_PASSWORD="${POSTGRES_PWD}"
SQL="temporal-sql-tool --plugin postgres12 --ep ${POSTGRES_SEEDS} -p ${DB_PORT}"

# Wait until Postgres listens on TCP (belt and braces next to the compose healthcheck).
i=0
until nc -z "${POSTGRES_SEEDS}" "${DB_PORT}"; do
    i=$((i + 1)); [ "$i" -ge 30 ] && { echo "postgres not reachable"; exit 1; }
    echo "waiting for postgres ($i)"; sleep 2
done

for db in temporal temporal_visibility; do
    schema=temporal
    [ "$db" = "temporal_visibility" ] && schema=visibility
    if ! first_err=$($SQL --db "$db" update-schema --schema-name "postgresql/v12/$schema" 2>&1); then
        echo "Initialising schema versioning in $db"
        if ! $SQL --db "$db" setup-schema -v 0.0 ||
           ! $SQL --db "$db" update-schema --schema-name "postgresql/v12/$schema"; then
            echo "Schema setup failed for $db. First update-schema error was:" >&2
            echo "$first_err" >&2
            exit 1
        fi
    fi
    echo "Schema up to date: $db"
done
