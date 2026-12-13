# Review: fix/backend-backup

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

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
