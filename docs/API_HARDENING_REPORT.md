# API hardening (section 4): closing report

Owner brief 2026-12-11. Four PRs, one at a time. Decisions: `docs/DECISIONS.md`
(2026-12-11 and 2026-12-12 rows). Security rules moved: 8 (rate limits) to partial, 10
(log sensitive operations) to done (`docs/SECURITY.md` "The 12 rules").

| Part | PR | Branch | What |
|---|---|---|---|
| 1 | #65 | `fix/backend-api-versioning` | every route under `/api/v1` |
| 2 | #66 | `fix/backend-api-rate-limit` | rate limits |
| 3 | #68 | `fix/backend-api-logging` | structured logs, request ids |
| 4 | this PR | `fix/backend-api-audit` | audit coverage |

## 1. Routes moved

All 41 operations are served under `/api/v1` (the contract in `openapi.json`). Each old
path still answers as a hidden alias for one release, with `Deprecation` and `Link`
headers pointing at the new path. The robot callbacks keep `/rpa/...` and also answer at
`/api/v1/rpa/...`; operation ids did not change. `web/` moved to `/api/v1` in #67.

## 2. Limits

Keyed by (tenant, internal user id) after sign-in, by client address for anonymous calls.
Over the limit: 429 + `Retry-After` + an Arabic message. Defaults (`RATE_LIMIT_*`):

| Who / what | Limit |
|---|---|
| Signed-in reads | 300 / minute per user |
| Signed-in writes | 60 / minute per user |
| Admin writes | 30 / minute per user |
| Certificate upload (LLM) | 10 / minute per user, 100 / day per tenant |
| Anonymous: failed sign-ins, tab beacon | 120 / minute per address |
| Robot callbacks | 120 / minute per run and token |

`X-Forwarded-For` counts only behind `RATE_LIMIT_TRUSTED_PROXIES`. Counters are in memory:
**before production with more than one API process, a shared store or a limit at the
reverse proxy is needed** (open, owner).

## 3. Log sample

`LOG_FORMAT=json`, one line per request (a refused approval; the same `request_id` is on
the `audit_log` row and on the worker's lines for what the request started):

```json
{"ts": "2026-12-12T14:05:22.319Z", "level": "INFO", "logger": "balady_watch.access", "message": "request", "request_id": "4c0d1f0e9a2b4c6e8f1a2b3c4d5e6f70", "tenant_id": "deraah", "user_id": 7, "method": "POST", "route": "/api/v1/tasks/{task_id}/decide", "status": 403, "duration_ms": 11.3}
```

Never in a log line: the email, the query string, path values, tokens, cookies, presigned
URL signatures, provider keys (`app/redaction.py`).

## 4. Audit coverage

The table is in `docs/AUDIT.md` "Coverage". Before part 4: users and roles, robot registry,
portal accounts, task decisions, hand-offs, people's uploads, Nafath, renewals. Added in
part 4: case open and close, the daily check, robot run start / launch / cancel / result /
tab closed / timeout, robot uploads, license create / edit / import, used email links, demo
data, and refused attempts (`access.denied`). Every row now has `outcome` and `request_id`.
`GET /admin/audit-log` pages by cursor.

Asked for and not possible yet: **case cancel** and **document download** have no operation
in the code, so they have no row; `docs/AUDIT.md` says what to add with them.

## Left open (owner)

1. Shared rate-limit store or proxy limit before production with several API processes.
2. `agent_steps` is not append-only at the database level: add a trigger, or copy agent
   verdicts to `audit_log`.
3. Retention and export of `audit_log`; filters on the audit read (with the admin screen).
4. When to remove the old-path aliases (kept "for one release"; the robot still calls
   `/rpa/...`).
5. Not added, as agreed: Celery, a repository layer, Authlib, Redis, password hashing.
