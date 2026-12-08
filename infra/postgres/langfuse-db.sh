#!/bin/sh
# Profile "observability" (langfuse-init): the Langfuse role and database. Idempotent, and
# also works on a Postgres volume created before the profile existed (initdb scripts run
# only on an empty volume). The password goes in as a psql variable (:'pw').
set -eu

if ! psql -tAc "SELECT 1 FROM pg_roles WHERE rolname = 'langfuse'" | grep -q 1; then
    psql -v ON_ERROR_STOP=1 -v pw="$LANGFUSE_DB_PASSWORD" <<-'SQL'
        CREATE ROLE langfuse LOGIN PASSWORD :'pw';
SQL
else    # keep the role in step with .env (a regenerated secret on a surviving volume)
    psql -v ON_ERROR_STOP=1 -v pw="$LANGFUSE_DB_PASSWORD" <<-'SQL'
        ALTER ROLE langfuse PASSWORD :'pw';
SQL
fi
if ! psql -tAc "SELECT 1 FROM pg_database WHERE datname = 'langfuse'" | grep -q 1; then
    psql -v ON_ERROR_STOP=1 -c "CREATE DATABASE langfuse OWNER langfuse"
fi
echo "langfuse database ready"
