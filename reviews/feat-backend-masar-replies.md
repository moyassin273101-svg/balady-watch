# Review: feat/backend-masar-replies

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: owner (Mohamed Yassin <moyassin273101@gmail.com>); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 4:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...7f8999986b45 on 2026-12-21 10:19._

### Verdict
`changes requested`

### Findings
1. **[major]** tests/test_masar_mock.py:35 — rule §7 (code rules) / CI Lint: there are three blank lines (32-34) between `test_the_mock_robot_reports_an_uncertain_branch` and the next test, so `ruff check .` fails with E303 "Too many blank lines (3)". `ruff` is a step of the required "Backend (unit tests + API contract)" job (`.github/workflows/ci.yml` "Lint (ruff)") and of the `ruff-check` pre-commit hook, so the branch is red. Fix: leave two blank lines.

2. **[minor]** app/services/masar_replies.py:48 — rule §1.1 + design `renewal-v4-design.md` §g ("Input checks"): `replied_at()` only checks "full ISO 8601 with offset, year 2000–2100"; the design also requires the time to be **not in the future and not before the request was opened**. A robot with a skewed clock can store a reply dated before `masar_requests.opened_at` or in the future. Fix: in `_item`, after parsing, refuse when `when > at` or `when < request.opened_at` (both naive UTC) with an Arabic `detail`.

3. **[minor]** app/services/masar_replies.py:151 — rule §1.1 + contract §5 / `docs/features/masar-batch.md` §4: a late reply is stored without a finished `robot_runs` row (`run_row` is only called in `_record`), `masar_requests.reply_run_id` stays `NULL`, and no timeline line is written, while the contract says every result item writes a finished batch `robot_runs` row and the handoff lists `robot_runs` as written for results. Fix: write the run row (`run_row(...)` with status `done`) and set `reply_run_id`, or document the exception in the contract and the feature file.

4. **[minor]** app/services/masar_work.py:81 — rule §1.1: `.limit(limit)` is applied in SQL before `_lapsed()` drops the tasks that reach `MAX_ATTEMPTS` and are handed to the licensing manager (lines 122-126), so a `work` call can return fewer than `limit` items — even none — while claimable tasks wait; the `if len(tasks) >= limit: break` guard is now dead. Fix: exclude tasks that are about to give up from the limited query (or over-fetch and loop) so `limit` counts claimed items.

5. **[nit]** app/services/masar_replies.py:136 — rule §1.1 + contract §4 (`already_recorded` = "same item, same values"): the comparison is `(closure, reply_text)` and ignores `replied_at`, so a repeat with a corrected date is silently `already_recorded`, while the same closure with a trivially different text raises a conflict alert to the licensing manager. Fix: compare the recorded answer (closure) only, or normalise the text before comparing, and say in the contract what counts as "same answer".

6. **[nit]** app/services/masar_replies.py:68 — rule §7.2 (user-facing text): the Arabic detail hardcodes "2000" instead of `MAX_REPLY` (line 37); the two drift apart. Fix: `f"نص الإفادة حتى {MAX_REPLY} حرف"`.

7. **[nit]** app/models/cases.py:164 / alembic/versions/0026_batch_claim_client.py:24 — rule §9.2 (query on a large table): `_held` filters on `tasks.batch_client_id`, the new column has no index (0025 indexed `batch_claim_id`), so every `work` retry scans the tenant's tasks. Fix: `index=True` on the column plus `batch.create_index(...)` in 0026.

### Notes
- Pre-0026 leases have `batch_client_id = NULL`: a `request_key` retry right after deploy will not return the pre-deploy claim and will claim new items instead. No item is double-claimed (the lease filter still excludes them); harmless, but worth knowing at rollout.
- The new `if task.state != "pending"` guard (masar_replies.py:102) and `WAITING = ("pending",)` will break design §e (PR 4): if the wait-stage escalation sets a step-2 task to `escalated`, `/work` stops offering it and a valid reply becomes `invalid`. Keep the escalation state open (or widen both checks) in PR 4.
- `docs/features/masar-batch.md`, `docs/AUDIT.md`, `docs/REVIEW_GATE.md`, `docs/LAYOUT.md`, `CLAUDE.md` (migration 0001→0026) and the contract agree with the code: every audit action in the diff (`masar.reply`, `masar.reply_late`, `masar.reply_conflict`, `masar.reply_refused`) is listed and written; the verdict/status lists match `docs/rpa/MASAR_ROBOT_CONTRACT.md`.
- I could not check the PR body's "MCP verification" and "Security review (Claude, extra layer)" sections (checklist §9.1, §10.3) from the diff; the `feat/backend-masar-replies` row is present in `docs/REVIEW_GATE.md` with the Codex-round debt noted.
- The Postgres claim test (`tests/test_masar_claim_pg.py`) asserts the invariant correctly (sum == `CASES`, disjoint) and exercises the 0026 migration on a real Postgres; no flake path found from SKIP LOCKED ordering.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...5e557bb251c6 on 2026-12-21 10:36._

### Verdict
approve with nits

### Findings
1. **[minor]** `app/services/masar_replies.py:150-166` — rule 1.1 (edge cases) / design §c: `_late` stores the late answer but never releases the task's batch lease (`release(task)`), unlike the active path at line 109 and `finish_task`. If the case was closed via `supersede._end_case`, the task is `cancelled` while still carrying `batch_claim_id`/`batch_claimed_until`; the `no_reply` branch (lines 154-155) also returns `case_closed` without the claim release design §c promises. Stale lease fields remain indefinitely and `_held` can return the closed task on a retry with the same `request_key`. Fix: call `release(task)` in `_late` before returning in both branches (after `check_claim` has passed), and assert `opened.batch_claim_id is None` in `test_a_late_reply_is_stored_and_reopens_nothing`.

2. **[nit]** `app/services/masar_replies.py:101-103` — rule 1.1 / contract §3: `request.state == "replied"` routes to `_repeat` before `check_claim`, so a `done` repeat or `conflict` needs no live claim; a client that never claimed the work (or whose lease expired after the first result) can still raise a conflict alert and write a denied audit, contrary to design §c ("A reply robot cannot report without having called `/work` first"). Because the first result's `finish_task` releases the claim, genuine repeats can never pass `check_claim`; the exemption is inherent and mirrors `_opened` at `masar_results.py:179-188`. Fix: document this post-answer repeat exemption in `MASAR_ROBOT_CONTRACT.md`/the docstring, or if `conflict` is meant to require a claim, separate it from `already_recorded`.

3. **[nit]** `orchestrator/mock_batch.py:69` and `tests/test_masar_replies.py:31` — rule 7 (Code rules; `docs/CODE_RULES.md` "one source of time"): these use `datetime.now(UTC)` instead of `app.timeutil.utc_now()`, which the rule names as the source of "now" in code and tests; `test_time_sources.py` does not scan `orchestrator/` or aware `datetime.now(UTC)` calls, so it passes unnoticed. Fix: use `utc_now().replace(tzinfo=UTC).isoformat(timespec="seconds")` in both places.

### Notes
- Verified tenant scoping, unknown-verdict non-disclosure, 401/403/404/409 handling, per-item transactions, the verdict set, Arabic messages, and audit actions against `docs/AUDIT.md` and `tests/test_audit_api.py`.
- Verified the `masar_request_no`/`replied_at`/`closure`/`reply_text` bounds and the 5-minute skew window against design §c, §g and contract §3.
- File and function sizes are within limits (`masar_replies.py` 166 lines, `masar_results.py` 283, `masar_work.py` 172, `api/batch.py` 84; new tests within 500).
- `docs/features/masar-batch.md` test list matches the actual test names and behavior; the mock robot reads its token from the environment only and never prints it.
- No secrets, real license numbers or customer data appear in the diff.

## Round 3

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...965aa3d24798 on 2026-12-21 11:28._

### Verdict
owner approval

### Reason
Round 2 approved with nits; its 3 nits fixed in 965aa3d (lease release on late reply + test, utc_now); reviewed by architect; all AI reviewers down (rate limit / 503)

### Approved commits
- 965aa3d fix: review round 2 - a late reply releases its lease; one source of time; repeat rule documented

### Findings
None.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...8259bcce7c91 on 2026-12-21 11:46._

### Verdict
owner approval

### Reason
Merge of origin/main (#129, #113): only conflict was the features README index row; Masar tests pass; AI reviewers down

### Approved commits
- 8259bcc Merge remote-tracking branch 'origin/main' into feat/backend-masar-replies

### Findings
None.
