-- Read-only Postgres role for the Postgres MCP server (docs/MCP.md). Local dev only.
-- Idempotent: safe to run again (it also re-applies the password and the grants).
-- Applied by `powershell -File scripts/infra.ps1 mcp-role`, which runs psql inside the
-- postgres container as the app DB owner and sets three psql variables over stdin:
--   pw     the role's password (MCP_DB_PASSWORD from .env; never on a command line)
--   db     the app database (POSTGRES_DB)
--   owner  the role that creates the app tables (POSTGRES_USER), for default privileges
\set ON_ERROR_STOP on

SELECT format('CREATE ROLE bw_mcp_readonly LOGIN PASSWORD %L', :'pw')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bw_mcp_readonly') \gexec

-- No superuser, no role/db creation, no replication, no RLS bypass, no inherited grants.
ALTER ROLE bw_mcp_readonly WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT
    NOREPLICATION NOBYPASSRLS PASSWORD :'pw';
-- Defaults for every session. The grants below are the real boundary: the role has no
-- INSERT/UPDATE/DELETE/TRUNCATE or CREATE anywhere, even if a session turns these off.
ALTER ROLE bw_mcp_readonly SET default_transaction_read_only = on;
ALTER ROLE bw_mcp_readonly SET statement_timeout = '10s';

GRANT CONNECT ON DATABASE :"db" TO bw_mcp_readonly;
GRANT USAGE ON SCHEMA public TO bw_mcp_readonly;
REVOKE CREATE ON SCHEMA public FROM bw_mcp_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO bw_mcp_readonly;
-- Tables created later by migrations (as the owner) are readable too.
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner" IN SCHEMA public
    GRANT SELECT ON TABLES TO bw_mcp_readonly;

SELECT 'bw_mcp_readonly ready' AS status;
