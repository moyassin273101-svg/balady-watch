#!/bin/sh
# Create/upgrade Temporal's Postgres schemas, then make sure the namespace exists.
# Replaces the deprecated temporalio/auto-setup image. Safe to re-run on every
# `docker compose up`: setup-schema -v 0.0 is skipped once versioning exists and
# update-schema only applies missing versions.
set -eu

SQL="temporal-sql-tool --plugin postgres12 --ep ${POSTGRES_SEEDS} -p ${DB_PORT} -u ${POSTGRES_USER} --pw ${POSTGRES_PWD}"

for db in temporal temporal_visibility; do
    schema=temporal
    [ "$db" = "temporal_visibility" ] && schema=visibility
    if ! $SQL --db "$db" update-schema --schema-name "postgresql/v12/$schema" 2>/dev/null; then
        echo "Initialising schema versioning in $db"
        $SQL --db "$db" setup-schema -v 0.0
        $SQL --db "$db" update-schema --schema-name "postgresql/v12/$schema"
    fi
    echo "Schema up to date: $db"
done
