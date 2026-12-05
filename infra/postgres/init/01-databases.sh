#!/bin/sh
# Runs once, on the first start of an empty Postgres volume (docker-entrypoint-initdb.d).
# Creates one login role + database per service. The app database (POSTGRES_DB) and its
# owner (POSTGRES_USER) are created by the postgres image itself.
set -eu

# Passwords go in as psql variables (:'var' quotes them), so any character is safe.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB"      -v kc_pw="$KEYCLOAK_DB_PASSWORD" -v temporal_pw="$TEMPORAL_DB_PASSWORD" <<-'SQL'
    CREATE ROLE keycloak LOGIN PASSWORD :'kc_pw';
    CREATE DATABASE keycloak OWNER keycloak;

    CREATE ROLE temporal LOGIN PASSWORD :'temporal_pw';
    CREATE DATABASE temporal OWNER temporal;
    CREATE DATABASE temporal_visibility OWNER temporal;
SQL
