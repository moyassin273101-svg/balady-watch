---
name: logging-request-id
description: Conventions for log lines and request ids when adding logging, a middleware, a Temporal activity or an error path - structured fields, X-Request-ID propagation, redaction, and what must never be logged.
---

# Logging and request ids

Code: `app/logging_setup.py`, `app/log_context.py`, `app/redaction.py`,
`api/request_context.py`, `api/failsafe.py`, `workflows/context.py`. Decision:
`docs/DECISIONS.md` 2026-12-11; sample lines: `docs/API_HARDENING_REPORT.md` §3.

## How it works
- `configure_logging()` once per process (API, worker, CLI). `LOG_FORMAT=json` writes one
  object per line; `text` (default, local) puts the same fields after the message.
- **Fields on every line:** `ts` (UTC), `level`, `logger`, `message`, and when known
  `request_id`, `tenant_id`, `user_id` (the internal id), `method`, `route` (the template),
  `status`, `duration_ms`, `run_id`, `workflow_id`, `activity`.
- **Request id:** the caller's `X-Request-ID` when it is 8-64 safe characters
  (`[A-Za-z0-9._-]`), else a new one. It is on the response header, in the 500 body, on every
  log line of the request, on the `audit_log` row (`request_id`) and on the case events the
  request writes, from where it travels as a Temporal header to the workflow and its
  activities.
- **One access line per request** (`balady_watch.access`), refusals (401/403/429) included.
- **Errors:** an uncaught error is a 500 with an Arabic message and the request id; the
  trace is logged once, redacted (rule 9).

## When you write code
- Use the stdlib logger of the module: `log = logging.getLogger(__name__)`. No `print` in
  `app/`, `api/`, `workflows/`, `agents/`.
- Do not pass the request id around by hand: the log filter adds the fields. Extra context
  goes through `extra={...}` with a field name from `FIELDS`, or into the message.
- A new entry point (a middleware, a worker loop, a CLI command that writes) sets the
  context through `app.log_context` so its lines and its audit rows carry an id.
- A new Temporal activity or workflow keeps the interceptor of `workflows/context.py`: never
  build a client or worker without it.
- Messages in English (logs are for operators); user-facing text stays Arabic.

## Never in a log line
- The user's email or name (use the internal `user_id`), the query string, path values,
  request or response bodies, headers, cookies, file contents.
- Tokens, passwords, API keys, presigned URLs. `redact()` is a net, not a licence: do not
  log them in the first place.
- Customer or license data beyond ids.

## Tests
`tests/test_logging.py` (fields, redaction, the access line) and
`tests/test_internal_errors.py` (500 shape). A new field or entry point adds its case there.
A sensitive operation is audited as well as logged: skill `audit`.
