# Branches, pull requests and the review gate

The full text of the team's branch, PR and review rules (moved from `AGENTS.md` "Branches and
pull requests" and "Review gate", and `CLAUDE.md` "Workflow"; `AGENTS.md` keeps the rules that
always apply). How to run a round: skill `review-round`. Owner approval: skill
`owner-approval`. The checks `main` requires: skill `ci-and-ruleset`.

## Branches and pull requests

- `main` is protected twice: the GitHub ruleset `protect-main` (required checks, skill
  `ci-and-ruleset`) and the local pre-push hook (`.githooks/pre-push`). Never push to `main`,
  never merge a PR: the owner merges.
- **`--no-verify` is forbidden** for every agent and human, on `git commit` and `git push`
  (also `-n`, `core.hooksPath` changes, or deleting hooks). If a hook blocks you, fix the cause
  or stop and ask the owner.
- One-time setup per clone: `powershell -File scripts/setup-dev.ps1` (git hooks, and the
  Playwright MCP secrets file `.playwright-mcp/secrets.env`, see `docs/MCP.md`).
- **One working tree per agent.** The backend Claude Code session works in `balady-watch/`,
  the frontend Claude Code session in the worktree `balady-watch-web/`. Never run `git checkout`/`switch`/`worktree add` from another
  agent's folder: it changes that agent's branch under it. Create worktrees from your own
  folder (`git -C ../balady-watch-web ...`), and check `git branch --show-current` before
  every commit.
- Branch names: `feat/backend-<topic>` (backend session), `feat/web-<topic>` (frontend
  session). Fixes may use `fix/backend-<topic>` / `fix/web-<topic>`; docs and tooling:
  `docs/backend-<topic>`, `chore/backend-<topic>`.
- Commits: one logical change each, conventional prefixes (`feat:`, `fix:`, `test:`,
  `refactor:`, `docs:`, `chore:`, `ci:`), in English.
- Every PR uses `.github/pull_request_template.md` and must pass CI.

## The backend session's flow for one PR

- Work on `feat/backend-<topic>` branches. Never push to `main`, **never `--no-verify`**,
  never merge a PR yourself.
- Hooks (`scripts/setup-dev.ps1`): pre-commit runs gitleaks + semgrep + bandit + ruff +
  eslint (web/) + the file size rule; pre-push
  refuses any code commit not covered by an independent round (or a signed owner approval:
  `.\scripts\review.ps1 -OwnerApprove -Reason ...`, run by the owner only, never by an agent)
  in `reviews/<branch>.md`, and any last round with a blocker/major finding.
- Before opening a PR: `pytest`, then `powershell -File scripts/review.ps1` (backend chain:
  CodeRabbit CLI → opencode deepseek → another OpenCode Zen free model → Gemini → Groq; never the author's model
  and never a Claude model for Claude-written code), fix, re-run — **at most 3 AI rounds** (the review + two fix rounds; a fix
  after the third needs the owner's approval round). Commit the review file,
  summarize it in the PR, and list what is left under "Remaining review findings".
- If a reviewer CLI asks for an interactive login, stop and tell the owner.
- PRs touching auth/permissions/tokens owe a Codex round after 2026-12-22 (table below).
- Open PRs with `gh pr create`; the body follows `.github/pull_request_template.md`.
- MCP use is part of done: follow the skill `mcp-workflow` (Context7, Postgres, Playwright,
  Chrome DevTools, k6, semgrep, GitHub) and fill the PR's "MCP verification" section
  (`docs/MCP.md`).
- Before the review round of a PR that changes code: the skill `pr-security-review` (Claude's
  own `/security-review`, an extra layer). A feature PR: the skill `feature-handoff`
  (`docs/features/<feature>.md`).

## Review gate

Every commit that reaches GitHub has been reviewed by a model **other than the one that wrote
it**, or explicitly approved by the owner (owner approval, labelled as such on the PR). Enforced by git hooks (enable once per clone: `powershell -File scripts/setup-dev.ps1`):

- **pre-commit** (`.pre-commit-config.yaml`): gitleaks (secrets), semgrep and bandit
  (security, see below), ruff (`[tool.ruff]` in `pyproject.toml`), eslint on staged `web/`
  files with `web/`'s own config, the file size rule (`AGENTS.md` "File size") and `instruction-files`
  (`CLAUDE.md` and `AGENTS.md` within 120 lines, skills valid).
- **pre-push** (`scripts/review_gate.py`): refused unless `reviews/<branch>.md` is committed,
  its last round is by an independent reviewer (opencode, gemini, claude, codex; never an
  author "self-check") or is a signed owner approval, every code commit after the reviewed one is reviewed, and the last
  round has no `blocker`/`major` finding (`minor`/`nit` don't block). A missing or stale
  review is run on the spot; if the reviewer fails, the push is refused with the reason.

### Running a review

1. Unit tests pass locally (`pytest`; integration tests are excluded by default).
2. `powershell -File scripts/review.ps1` reviews `git diff origin/main...HEAD` against
   `docs/REVIEW_CHECKLIST.md` and appends a round to `reviews/<branch>.md`
   (`/` → `-`). Commit that file. **At most 3 rounds** (review + two fix rounds).
3. Summarize the review in the PR and list what is open under "Remaining review findings".

Reviewer order (models in `.env`, documented in `.env.example`):

| Branch | Order |
|---|---|
| backend branches (written by the backend Claude Code session) | the CodeRabbit CLI (`scripts/review_coderabbit.py`) → `opencode run` `REVIEW_MODEL_BACKEND` (deepseek) → `REVIEW_MODEL_BACKEND_FALLBACK` (another OpenCode Zen free model) → Gemini (`google-genai`, `REVIEW_MODEL_GEMINI`) → Groq (`scripts/review_groq.py`, `GROQ_REVIEW_MODEL`) |
| `feat/web-*`, `fix/web-*` (written by the frontend Claude Code session since 2026-12-06) | the same: CodeRabbit CLI → `REVIEW_MODEL_WEB` (deepseek) → `REVIEW_MODEL_WEB_FALLBACK` (mimo) → Gemini → Groq |

- **CodeRabbit CLI** (2026-12-22, first in the chain; `-Reviewer coderabbit` runs it alone):
  the owner installs the CLI (`coderabbit` / `cr` on PATH, or the Windows installer's
  `%LOCALAPPDATA%\Programs\coderabbit`) and **signs in to it** (`coderabbit auth login` in
  the owner's own terminal). Agents never run `auth login` / `logout` and never read its credentials.
  `scripts/review_coderabbit.py` checks `coderabbit --version` and
  `coderabbit auth status --agent` (read-only), then runs
  `coderabbit review --agent --fresh --base <base> -c AGENTS.md CLAUDE.md docs/REVIEW_CHECKLIST.md`
  in the repository root: `--base` is the gate's base (`origin/main`, else `main`), so the
  whole branch is reviewed against the merge base; `--fresh` never reuses a local
  checkpoint (a reused one would skip part of the diff); `--agent` gives NDJSON findings;
  `-c` passes the project rules as instructions. `--use-credits` is never passed: a review
  past the plan's included limit is "limit". Timeout `REVIEW_CODERABBIT_TIMEOUT_MIN`
  (default 30).
  - **Unavailable** (the chain moves on; never a pass): CLI missing, not signed in, its
    status unreadable, a rate / plan limit or paid continuation, a network or other error,
    the timeout, no `complete` event, `status: review_skipped`, or **files it did not
    review** (the diff compared with its `reviewedFiles`; an `outcome` other than `completed`
    or `completed_with_warnings`, a non-zero exit, or unreviewed files it does not name),
    other than generated ones (`openapi.json`, `*.gen.ts`, `api.d.ts`, lockfiles,
    `reviews/`) and images under `docs/` (png, jpg, jpeg, gif, webp, svg; an image elsewhere
    still counts), which are only listed in the round's notes. Nothing printed carries a token,
    a key or the account's details.
  - **Severities** (the round is written in the same format as the other reviewers,
    reviewer `coderabbit-cli`, with the CLI version in its notes):

    | CodeRabbit | Gate |
    |---|---|
    | critical | blocker |
    | high, major | major |
    | minor | minor (major when it is a security finding) |
    | trivial, info, none | nit (major when it is a security finding) |

    A security finding is recognised by its category or its words (security, vulnerability,
    injection, XSS, CSRF, SSRF, IDOR, path traversal, auth bypass, unauthorized,
    cross-tenant, a secret / token / key logged or leaked, ...: `SECURITY` in the script);
    a wrong promotion only makes the gate stricter.
    The verdict is `changes requested` with any blocker/major, `approve with nits` with
    others, else `approve`. Tests: `tests/test_review_coderabbit.py`.
- **Groq** (2026-12-21) runs only when opencode and Gemini failed (limit, 503, no key):
  `scripts/review_groq.py` calls Groq's OpenAI-compatible chat API with `httpx` (already a
  dependency), key `GROQ_API_KEY` (env, `.env` or the Windows User environment; never
  printed, redacted from errors). Model `GROQ_REVIEW_MODEL`, default `openai/gpt-oss-120b`:
  a production model on Groq's models page (not preview), 131K-token context, reasoning, and
  not a Claude model. 429/413/408/5xx/network = "limit", so the chain moves on. A Groq
  round is an independent round for the gate (`review_gate.py` `INDEPENDENT`);
  `-Reviewer groq` runs it alone. Tests: `tests/test_review_groq.py`.
- **Groq on the free tier: the diff in parts, never cut** (owner decision 2026-12-21: no
  paid tier and no smaller limit). The free tier allows about 8000 tokens per minute
  (`GROQ_REVIEW_TPM`), less than one prompt with the full rules and a normal diff. So
  `scripts/review_chunks.py` splits the diff (whole files where they fit, else between lines
  with the file header repeated) into parts that fit the limit, each sent with the review
  instructions and the short rules (`scripts/review_rules_short.md`), in order. Between parts
  it waits as Groq's `x-ratelimit-remaining-tokens` / `x-ratelimit-reset-tokens` (or
  `retry-after`) say, 60 s when they are missing. A failed part is retried once; if it fails
  again the **whole round fails** ("limit") and the chain moves on: a round never passes
  without having seen the whole diff. The round also fails at 15 minutes. The parts'
  answers become one round: the strictest verdict, every finding (most severe first), and a
  note with the number of parts.
- **No Claude reviewer for Claude-written code** (2026-12-13). `claude -p`
  (`REVIEW_MODEL_CLAUDE`, read-only tools) is the last link of the chain only when the side's
  author model (`REVIEW_AUTHOR_MODEL_BACKEND` / `REVIEW_AUTHOR_MODEL_WEB`, both a Claude model
  by default) is not a Claude model. Otherwise every Claude candidate is dropped, whatever
  `REVIEW_MODEL_*` says (an old `.env` with `REVIEW_MODEL_WEB=claude` included), and
  `-Reviewer claude` is refused. `review.ps1 -ShowChain` prints the chain of the current
  branch without running it (`tests/test_review_tools.py`).
- Usage/rate limits, timeouts and malformed answers move to the next reviewer; a candidate
  equal to the author model (`REVIEW_AUTHOR_MODEL_*`) is skipped. The file header records
  who reviewed and why it moved on. If every reviewer fails, nothing is recorded and the
  script (and the push) fails.
- A fourth AI round exists only as a logged owner decision for one branch: the line
  `**Extra round (owner decision <date>):** round 4 of <branch>, reviewer <name> - <why>` in
  `reviews/<branch>.md`, then `review.ps1 -ExtraRound -Reviewer <name>`. Agents never write
  that line without the owner's decision in the conversation, and never a second one.
- If opencode or codex asks for an interactive login, the review stops: the owner logs in.
  The CodeRabbit CLI never prompts: signed out, it is unavailable and the chain moves on.
- The opencode reviewer uses `.opencode/agents/reviewer.md` (opencode 2.x rules: everything
  denied, then read and glob allowed, no grep, `.env` reads denied at every depth); `claude -p` gets the diff inline with only Read/Grep/Glob, and `.env`, `.playwright-mcp/`, key and certificate files (`*.pem`, `*.key`, `*.p12`, `*.pfx`, `*id_rsa*`, `*id_ed25519*`, `*id_ecdsa*`, `*id_dsa*`) denied, as in the opencode agent (probed on the real CLI with decoy files, 2026-12-13);
  Gemini receives text only. The pre-commit gitleaks scan also covers committed review files.
- **Dependabot PRs** need no review file when the PR is opened by `dependabot[bot]` from a
  branch of this repository (never a fork; GitHub's PR data, not the commit author), every
  commit is authored by it, and it only modifies dependency lines (`package.json` version
  strings, `pyproject.toml` requirement strings, `image:` lines in docker-compose files,
  `uses:` lines in `.github/workflows`, and a `pnpm-lock.yaml` whose every package comes from
  `https://registry.npmjs.org/` under its own name with a sha512 integrity:
  `docs/SECURITY.md` "Dependabot").
  The CI "Review gate" job only checks that (`scripts/dependabot_gate.py`, the base branch's
  copy); the commit status **"Dependabot gate (CI + Security green)"**, set by
  `.github/workflows/dependabot-gate.yml` when CI and Security finish, is green only if every
  check is. Any other file or line, or a person's commit on the branch: the normal gate,
  which refuses it without an independent review. The owner reads the diff and merges by
  hand once that status is green; nothing is auto-merged (`docs/SECURITY.md` "Dependabot").
- CI runs the same check on the PR head (`review_gate.py --ci`), so a push that skipped the
  hook still fails the PR. A hand-edited review file is not prevented by tooling: the owner's
  merge review is the last check.
- **Owner approval.** When the AI rounds are used up (or for a trivial change), the owner
  may approve the remaining commits in an interactive terminal:
  `.\scripts\review.ps1 -OwnerApprove -Reason "<why>"`. It records a round signed with the
  owner's git `user.name`/`user.email`, the reason and the approved commits; the gate and CI
  accept it, and CI posts a comment on the PR saying it is an owner approval, **not an AI
  review**. A code commit after it needs a new round. The script refuses non-interactive
  sessions and coding-agent sessions. **Agents never run `-OwnerApprove`** and never
  write or edit an `owner` round. They tell the owner the exact command instead.
- **AI review on GitHub** is a second opinion; it does not replace the local review, and
  none of it is a required check. See "AI review on GitHub" below.

### AI review on GitHub

One AI review per push to a PR, in this order (`.github/workflows/pr-agent.yml`):

1. **CodeRabbit** (GitHub App) reviews first.
2. **AI review fallback** (job, read-only token, no secret) runs
   `scripts/ai_review_fallback.py`: every 60 s, for at most 20 min, it reads the PR's reviews,
   comments, check runs and commit statuses. CodeRabbit is **done** when it reviewed the head
   commit or its check/status succeeded; it **failed** when it posted a rate-limit, review-limit
   or skip notice, its check failed, or nothing came in 20 min. The detection strings and the
   timeout are in one block at the top of the script (`LIMIT_PATTERNS`, `TIMEOUT_MINUTES`,
   `POLL_SECONDS`); tests: `tests/test_ai_review_fallback.py`.
3. **PR-Agent** (`/describe`, `/review`, `/improve`, `.pr_agent.toml`) runs only when the
   fallback job says CodeRabbit failed. Model: the variable `PR_AGENT_MODEL` (Gemini, key
   `GEMINI_API_KEY`); fallback model `deepseek/deepseek-v4-flash` through PR-Agent's
   `config.fallback_models` when the secret `DEEPSEEK_API_KEY` is set, then
   `groq/openai/gpt-oss-120b` when `GROQ_API_KEY` is set (a missing one: a warning, and it
   is left out). Comment commands (`/review`, `/ask ...`) by the owner or a collaborator
   always run PR-Agent; a fork's PR gets no automatic run (`docs/SECURITY.md` "Public
   repository").

Both jobs are advisory: neither is among the 7 required checks, and a red or skipped one
never blocks a merge.

### Security checks (part of the gate)

Static security analysis is part of the review gate, next to the AI review (which stays as it
is). The tools, what they check and how to read them: `docs/SECURITY.md`.

- **pre-commit:** semgrep (`p/python`, `p/typescript`, `p/owasp-top-ten`; ERROR blocks) and
  bandit on `app/ api/ agents/ workflows/` (Medium+ severity with Medium+ confidence blocks,
  `-ll -ii`; the rest is printed) on the staged files.
- **CI:** `.github/workflows/security.yml` on every PR and on `main`: semgrep (new findings
  block), bandit (same threshold, in the files the change touches), pip-audit, pnpm audit,
  trivy fs/config, checkov. High/Critical fails the job; so does a tool that did not run.
  Locally: `powershell -File scripts/security.ps1`.
- **The owner does not merge a PR whose Security job is red.** The repository is public and
  `main` has the ruleset `protect-main`, which requires the three Security jobs among its
  seven checks (skill `ci-and-ruleset`); the rule stays for anything the ruleset does not
  cover (the weekly scan, the Dependabot status).
- The security checks are never disabled, skipped or weakened (no removed hook, no lowered
  severity, no `|| true` on a gate) to get a change through.
- A false positive is marked where it is, with the reason on the same line:
  `# nosemgrep: <rule-id> - <why>` or `# nosec <BXXX> - <why>` (TypeScript: `// nosemgrep`).
  A bare marker without a reason is rejected in review. Every new marker is listed in the PR
  description.
- No tool sends code to an outside service: semgrep CE runs without login or metrics, and
  checkov runs with `--skip-download`.

### Codex reviews still owed

Codex's limit resets on **2026-12-22**. PRs touching authentication, permissions/roles/scopes,
assignment or tokens (Keycloak/JWT, Casbin, `user_roles`, `action_tokens`, robot callbacks)
that Codex has not reviewed get a Codex round (`scripts/review.ps1 -Reviewer codex`, up to 3
extra rounds). If the PR is open, before merge; if merged, on its merged diff
(`-Base <merge-base>`), with fixes in a follow-up `fix/backend-*` PR. Tracked in the
"Codex review owed" table below.

## Codex review owed

| PR / branch | Reviewed by | Mandatory? | Codex done |
|---|---|---|---|
| `feat/backend-repo-setup` | claude | no | — |
| `feat/backend-infra-compose` (#2) | claude | no | — |
| `feat/backend-db-alembic` (#5) | claude | no | — |
| `feat/backend-auth-keycloak` (P1 PR 3) | claude | **yes** — Keycloak JWT, Casbin, `user_roles`, admin role endpoints, audit log | ☐ after 2026-12-22 |
| `fix/backend-auth-followups` | claude | **yes** — `user_roles` unique indexes, last-admin lock, first-login race | ☐ after 2026-12-22 |
| `feat/backend-review-gate` | see `reviews/` | **yes** — last-admin check now counts grants (duplicate admin copy) | ☐ after 2026-12-22 |
| `feat/backend-case-model` (#13) | claude, gemini | **yes**: `cases:read` permission, branch-scoped case/asset queries | ☐ after 2026-12-22 |
| `feat/backend-rpa-bridge` (#16) | claude, owner approval | **yes**: robot callback and launch tokens, `robot_operator` role, `robots:*` permissions, token-only endpoints | ☐ after 2026-12-22 |
| `feat/web-robot-panel` (#17, web) | see `reviews/` | **yes**: Keycloak sign-in in the browser (oidc-client-ts), access token handling | ☐ after 2026-12-22 |
| `feat/web-robot-wiring` (#18, web) | gemini | **yes**: robot launch token (the `/abandon` beacon), shared Keycloak silent renew | ☐ after 2026-12-22 |
| `feat/backend-agent-read-api` (P2.3 A) | see `reviews/` | **yes**: `tasks:read` permission, `GET /me/tasks`, branch-scoped SSE stream | ☐ after 2026-12-22 |
| `feat/web-robot-js` (#20, web) | see `reviews/` | **yes**: the run's callback token passes through the browser (Robot JS input arguments); SDK telemetry must stay off | ☐ after 2026-12-22 |
| `fix/backend-agent-followups` | see `reviews/` | **yes**: who may close a hand-off (`close_handoff`: assignee / manager of an escalated task), human decision in `audit_log`, robot guards in `request_run` | ☐ after 2026-12-22 |
| `feat/backend-robot-registry` | see `reviews/` | **yes**: new `robots:manage` permission (admin, global grant), admin robot-definition endpoints, CLI role grant `set-robot-operator`, robot result callback (contract version check) | ☐ after 2026-12-22 |
| `feat/backend-agent-core` (P2.3 B) | see `reviews/` | **yes**: the agent's tool limits (no payment / terms / delete), robot runs requested without a user, default assignee from `user_roles` | ☐ after 2026-12-22 |
| `feat/backend-human-tasks` (#31, P2.5) | see `reviews/` | **yes**: email link tokens (made at send, stored SHA-256 only, one use, bound to the recipient, `POST /task-links/resolve`), new `approvals:decide` / `documents:create` permissions, who may complete/decide a task, document upload (content sniffing, 10 MB) | ☐ after 2026-12-22 |
| `fix/backend-api-audit` (api-hardening part 4) | see `reviews/` | **yes**: `get_principal` counts a suspended account against its rate limit and names it in the log fields before refusing; a signed-in user's 403 writes `access.denied` to `audit_log` (`api/audit_denied.py`); audit rows for robot runs, cases, licenses; cursor on `GET /admin/audit-log` | ☐ after 2026-12-22 |
| `feat/backend-robot-clients` (renewal v4 PR 2) | see `reviews/` | **yes**: robot client tokens (SHA-256 only, shown once, one tenant, closed action list, ≤ 1 year), batch-route guard, Keycloak path refuses `bwr_` tokens, `robots:manage` admin routes and CLI | ☐ after 2026-12-22 |
| `feat/backend-masar-batch` (renewal v4 PR 3) | see `reviews/` | **yes**: token-only batch endpoints (`/rpa/batch/{action}/work`, `/results`), tenant from the robot client, per-item verdicts that must not reveal another tenant's request numbers | ☐ after 2026-12-22 |
| `feat/backend-masar-replies` (renewal v4 PR 3b) | see `reviews/` | **yes**: reply results keyed by work_id and request number (unknown for any other pair, no cross-tenant hint); a held claim returned only to the client that made it | ☐ after 2026-12-22 |
| `feat/backend-masar-setup` (renewal v4 PR 3c) | see `reviews/` | **yes**: `POST /tasks/{task_id}/masar-branch` (branch scope, own or escalated task, other tenant 404), `GET /admin/portal-accounts` (robots:manage, no credentials) | ☐ after 2026-12-22 |
| `feat/backend-masar-adapter` (renewal v4 PR 3d) | see `reviews/` | **yes**: `POST /tasks/{task_id}/masar-branch` now also refuses (409) any escalation but `BRANCH_MATCH_UNCERTAIN` | ☐ after 2026-12-22 |
