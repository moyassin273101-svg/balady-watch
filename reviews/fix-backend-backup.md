# Review: fix/backend-backup

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash); round 3: gemini (gemini/gemini-3.8-flash); round 4: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...1f892e175375 on 2026-12-13 13:01._

### Verdict
approve with nits

### Findings
1. **[nit]** scripts/backup_run.py:42 — rule 7.1: Parameter `cipher` lacks a type annotation (suppressed via `# noqa: ANN001`). Fix: Annotate `cipher: backup_crypto.Plain | backup_crypto.Age`.
2. **[nit]** scripts/backup_run.py:62 — rule 7.1: Function `s3_client` lacks a return type annotation (suppressed via `# noqa: ANN201`). Fix: Annotate return type as `-> Any:` (using `from typing import Any`).
3. **[nit]** scripts/backup_run.py:76 — rule 7.1: Parameters `client` and `cipher` lack type annotations (suppressed via `# noqa: ANN001`). Fix: Annotate `client: Any` and `cipher: backup_crypto.Plain | backup_crypto.Age`.

### Notes
- Local backup and restore procedures are thoroughly documented in `docs/RECOVERY.md` with operational drill instructions and RPO/RTO expectations.
- Running restore verifications against unprivileged role `bw_restore_check` into throwaway databases cleanly enforces the untrusted-dump boundary.
- Integration tests properly cover age encryption round-trips, ledger validation, and the typed confirmation gate for live target replacements.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...c5e43dba3243 on 2026-12-13 15:07._

### Verdict
approve

### Findings
None.

### Notes
- **Security defense-in-depth**: Excellent sandboxing on the restore check — creating a disposable `bw_restore_check` role (`NOSUPERUSER NOCREATEDB NOCREATEROLE`) ensures that untrusted or tampered dumps cannot compromise live databases during verification.
- **Repository isolation**: `BACKUP_DIR` and key paths strictly validate that backup files and private keys cannot reside inside the git repository, reinforced by `.gitignore` entries.
- **Clean error and signal handling**: Interrupting backups (e.g. `KeyboardInterrupt` / Ctrl+C) safely sweeps unencrypted dumps and logs failure state without leaving plaintext artifacts behind.
- **Compliance with code rules**: All scripts, functions, and test files remain strictly within file and function length limits (max function length under 55 lines, code files under 260 lines, `CLAUDE.md` under 120 lines) with complete type annotations.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...8b7bc0bf77ee on 2026-12-13 15:17._

### Verdict
approve with nits

### Findings
1. **[minor]** scripts/backup_pg.py:129 — rule 1.1: `check_versions` matches the client version with `re.search(r"(\d+)(?:\.\d+)*\s*$", self.version())`, which requires the version digits/dots to appear at the very end of the output string. On environments where `pg_dump --version` includes distribution metadata at the end (e.g. `pg_dump (PostgreSQL) 16.4 (Ubuntu 16.4-1.pgdg22.04+1)` or `(Homebrew)`), the match returns `None` and raises a `BackupError` even when the server and client major versions match. Fix: Parse the major version immediately following `(PostgreSQL)`, e.g. `re.search(r"\(PostgreSQL\)\s+(\d+)", self.version())`.

### Notes
- Multi-tenancy and data isolation are respected: throwaway restores operate under the restricted `bw_restore_check` role (nosuperuser, nocreatedb, nocreaterole) and live restore safeguards prevent accidental execution in production.
- Secret redaction across logs and error paths in `backup_core.Log` and `backup_pg.py` is clean and thorough.
- The age encryption workflow, ledger verification, and pre-restore archive sanity checks ensure corrupted or tampered backups fail closed.

**Extra round (owner decision 2026-12-13):** round 4 of fix/backend-backup, reviewer gemini - covers 7035cc1, the pg_dump distribution-version fix raised as a minor in round 3 (the cause of the red "Backend - integration" job); no fifth round.

## Round 4

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...7035cc1ade3a on 2026-12-13 15:37._

### Verdict
approve

### Findings
None.

### Notes
- Retention policy in `scripts/backup_core.py` correctly ensures the newest complete backup is never pruned, even when older than `BACKUP_RETENTION_DAYS`.
- The restore verification sandbox role (`bw_restore_check`) is appropriately constrained to `nosuperuser`, `nocreatedb`, and `nocreaterole` with connections revoked from public, isolating untrusted dump executions from live databases.
- The redaction mechanism in `backup_core.Log` sanitizes known credentials and URI passwords before writing to console or disk.
- All new Python files stay within the ≤ 300 lines limit (and test files ≤ 500 lines), with all functions well below the 60-line maximum.
