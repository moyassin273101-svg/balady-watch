# AGENTS.md — Balady Watch team rules

Read this before touching the repo. It applies to every agent and human on the team.
The approved design is `docs/DESIGN.md` (v2) — it is the reference for everything.
Ignore `docs/archive/` (superseded design).

## Team and ownership

| Who | Role | Owns (may edit) |
|---|---|---|
| Claude Code | Backend + coordinator | `app/`, `api/`, `workflows/`, `infra/`, `alembic/`, `scripts/`, `tests/`, `cli.py`, `openapi.json`, repo config (`.github/`, `.githooks/`, `AGENTS.md`, `CLAUDE.md`, `docs/`) |
| Kimi | Frontend | `web/` only (Next.js + Refine) |
| Codex | Code reviewer | Nothing. Reviews diffs and writes `reviews/<branch>.md`; never edits code |
| Mohamed (owner) | Product owner | Everything; the only one who merges into `main` |

- Do not edit files outside your area. If you need a change there, write it in your PR
  description under "Requests to other owners".
- `dashboard/` (Streamlit) is **frozen**: bug fixes only, until `web/` replaces it.

## Branches and pull requests

- `main` is protected by a local pre-push hook (`.githooks/pre-push`). Never push to `main`,
  never bypass the hook (`--no-verify`), never merge your own PR.
- One-time setup per clone: `powershell -File scripts/setup-dev.ps1`.
- **One working tree per agent.** Claude works in `balady-watch/`, Kimi in the worktree
  `balady-watch-web/`. Never run `git checkout`/`switch`/`worktree add` from another
  agent's folder: it changes that agent's branch under it. Create worktrees from your own
  folder (`git -C ../balady-watch-web ...`), and check `git branch --show-current` before
  every commit.
- Branch names: `feat/backend-<topic>` (Claude), `feat/web-<topic>` (Kimi). Fixes may use
  `fix/backend-<topic>` / `fix/web-<topic>`.
- Commits: one logical change each, conventional prefixes (`feat:`, `fix:`, `test:`,
  `refactor:`, `docs:`, `chore:`), in English.
- Every PR uses `.github/pull_request_template.md` and must pass CI.

## Review process (before opening a PR)

1. Unit tests pass locally (`pytest`; integration tests are excluded by default).
2. Run `powershell -File scripts/review.ps1`. Codex reviews `git diff main...HEAD` against
   `docs/REVIEW_CHECKLIST.md`, non-interactively, and appends a round to `reviews/<branch>.md`
   (`/` in the branch name becomes `-`, e.g. `reviews/feat-backend-repo-setup.md`).
3. Fix the findings, then re-run the review. **At most two fix rounds.**
4. Commit `reviews/<branch>.md` in the PR. Summarize it in the PR description, and list
   anything still open under "Remaining review findings".

### Temporary reviewer while Codex is unavailable

- `scripts/review.ps1 -Reviewer codex|claude` (default `codex`). If Codex fails because of
  its usage limit, the script falls back to `claude` automatically.
- The `claude` reviewer is a fresh headless Claude Code session (`claude -p`) that did not
  write the code, limited to read-only tools; it uses the same checklist and output format.
- Round limit: 3 rounds in total per branch (review + two fix rounds). A branch reviewed by
  `claude` may additionally get up to 3 owed Codex rounds.
- The review file header records who reviewed (`Reviewed by:`) and flags
  "Codex review pending" when Codex has not reviewed the branch yet.
- Codex's limit resets on **2026-12-22**. After that, PRs reviewed by `claude` only get a
  Codex review (`-Reviewer codex`, committed to the same review file):
  - **Mandatory** for PRs touching authentication, permissions/roles/scopes, assignment,
    or tokens (Keycloak/JWT, Casbin, `user_roles`, `action_tokens`, robot callbacks).
    If the PR is still open, Codex reviews it before merge; if it was already merged, Codex
    reviews its merged diff (`-Base <merge-base>`) and findings are fixed in a follow-up
    `fix/backend-*` PR. Track these PRs in the "Codex review owed" list below.
  - Optional for all other PRs.

## API contract

- `openapi.json` at the repo root is the contract between backend and frontend.
- The backend regenerates it in the same PR as any API change:
  `python cli.py export-openapi`. CI fails if it is out of date.
- `web/` consumes `openapi.json` (generated types/clients). Kimi never edits it and never
  mocks an endpoint that contradicts it; missing endpoints are requested from the backend.

## Locked decisions (amend `docs/DESIGN.md` where they differ)

- **Identity vs. authorization:** Keycloak handles identity only (login, password, MFA,
  later Active Directory). Roles, `user_roles`, user scope (branches/regions),
  `assignment_rules` and `delegations` live in the platform DB and are enforced with
  Casbin, so admins manage them from the platform UI. The first admin is created with
  `python cli.py create-admin <email>`. Every role/assignment change is written to `audit_log`.
- **Tenancy:** every table has `tenant_id` from P1. Single tenant `deraah`; no SaaS UI yet.
- **Assets:** `licenses` becomes `assets` with a `kind` column; `License` stays as an alias
  so the Streamlit dashboard keeps working.
- **Legacy queue:** `renewal_jobs` is moved to a legacy table, never deleted. Keep the
  `cancelled` and `escalated` states and `new_expiry_date` on `done`.
- **Tokens** (email action links, robot callbacks) are stored as SHA-256 hashes only.
- **Tests:** unit tests use in-memory SQLite and never touch the network. Tests that need
  Postgres or Temporal are marked `@pytest.mark.integration` and run in CI.

## Environment

Windows + PowerShell, Python 3.11 (`py -3.11 -m venv .venv`), Docker Desktop.
Secrets come from env only (`.env` is git-ignored; document new vars in `.env.example`).

### Codex review owed

| PR / branch | Reviewed by | Mandatory? | Codex done |
|---|---|---|---|
| `feat/backend-repo-setup` | claude | no | — |
| `feat/backend-infra-compose` (#2) | claude | no | — |
| `feat/backend-db-alembic` (#5) | claude | no | — |
| `feat/backend-auth-keycloak` (P1 PR 3) | claude | **yes** — Keycloak JWT, Casbin, `user_roles`, admin role endpoints, audit log | ☐ after 2026-12-22 |
| `fix/backend-auth-followups` | claude | **yes** — `user_roles` unique indexes, last-admin lock, first-login race | ☐ after 2026-12-22 |
