# Balady violations

Status: backend in `feat/backend-violations`; web screen not built yet (request to the
frontend owner).

## Purpose
A daily snapshot robot reads the municipal violations Balady lists for the tenant's
licenses and sends them as they are. The platform stores them, links each to its license,
alerts on new ones and on objection deadlines, and never guesses at a reading it cannot trust.

## Roles
- Robot: a robot client token (`bwr_`, SHA-256 stored) holding the action
  `balady_violations` (`/admin/robot-clients`). The tenant is the token's.
- Readers: anyone with `assets:read`. A violation linked to a license follows that branch
  (`branch_scope("assets", "read")`); an unlinked one is visible to global scope only.

## Endpoints
| Route | Guard | Notes |
|---|---|---|
| `POST /api/v1/rpa/batch/balady_violations/snapshot` | robot client token (batch guard) | ≤ 100 items, one verdict per item, idempotent; contract `docs/rpa/SNAPSHOT_CONTRACT.md` |
| `GET /api/v1/violations` | `assets:read` + branch scope | filters `status`, `branch_id`, `needs_review`, `linked`, `invoice_status`, `deadline_within`, `q`; `limit`/`offset`; `X-Total-Count`; order: objection deadline ascending (none last), then id |
| `GET /api/v1/violations/summary` | `assets:read` + branch scope | `open`, `deadline_within_7_days` (trusted deadlines only), `open_fines_total`, `needs_review`, `unpaid_fines`, `unpaid_fines_total`, `repeated`, `unlinked` |

`/work` and `/results` answer 404 for `balady_violations`; `/snapshot` answers 404 for the
Masar actions.

## Data (migration `0028_violations`)
- `violations` (TenantScoped), unique (`tenant_id`, `violation_no`): the contract's fields,
  `asset_id`/`branch_id` (linked by `assets.number`, current license), `needs_review` +
  `review_reason`, `first_seen_at`, `last_seen_at`, `alerted_at`, `deadline_alerted_at`.
- `violation_runs`, unique (`tenant_id`, `run_key`): the first run ever is the first import.
- `alerts`: `asset_id` nullable; new `kind` (`license` default, `violation`,
  `violations_summary`), `violation_id`, `topic` (`new`, `deadline`, `review`); CHECK
  asset_id or violation_id set (or the summary kind); unique (`violation_id`, `topic`).
  Existing rows stay `license`. Downgrade **refuses** while a violation, a run or a non-license alert exists
  (count and the delete query in the message; nothing deleted).
- Migration `0032_violation_details` (2026-12-31): `violations.invoice_no`,
  `establishment_name`, `license_type`, `notes`, `raw_status` (all in `ViolationOut`), and
  `companies.cr_number`. The CR is the company's, never a key of a branch or a column of a
  violation (one CR covers several branches); it is written once from a linked violation.
  Alert topics `unpaid_fine` and `repeat` need no schema change (`alerts.topic` is free
  text under the unique key). Downgrade refuses while one of the new columns holds a value.
- Readers of license alerts filter `kind = 'license'` (`checks._already_alerted`,
  `renewal`, `outcomes`, `expiry_missing`); the Streamlit alert list uses outer joins.

## Rules (never guess; `app/violation_rules.py`)
Faults stored for review, the faulty field left empty: `shifted_columns` (a date in the fine),
`fine_unreadable`, `date_format` (not `YYYY-MM-DD`), `dates_inconsistent` (deadline before the
detection, more than 90 days after, or detection in the future: often a swapped day and
month), `details_unread`, `license_is_national_id` (never stored or logged),
`status_unknown`, `count_unreadable`. A fault never overwrites a stored value; a clean
reading clears the mark. Duplicates in one call: `duplicate`. Since 2026-12-31 also
`value_is_national_id` (an ID-shaped number anywhere in one of the new text fields: the
field is not stored, not logged) and `cr_unreadable` (not 10 digits).

## Alerts (`app/services/violation_alerts.py`)
- First import: one summary alert (total, unlinked, needs review), updated page by page,
  plus deadline alerts within 7 days. No `new` or `review` alerts.
- Later runs: one `new` per violation, linked or not; one `review` when a row needs review;
  one `deadline` when an open, trusted deadline is within 7 days. One per (violation,
  topic), enforced by the DB unique key.
- `unpaid_fine` (warn): invoice `unpaid` and a fine above zero. `repeat` (escalate): repeat
  count ≥ 2 (`violation_rules.REPEAT_FROM`). Raised once when a violation comes into the
  state, never on the first import (the summary counts both) and never again for a row that
  was already that way. A row stored before this change that is already unpaid or repeated
  therefore raises no alert: it shows in `GET /violations/summary`.

## Demo
`demo-seed` adds five fake violations (`DEMO-V-1001`…`1005`): linked, one unlinked, one
closed, one needing review.

## Tests
`tests/test_violations_snapshot.py`: happy path, repeat and update, first import, unlinked
alert, duplicates, > 100 items, every fault, good values kept, national ID, review instead
of deadline, one bad item, violation vs expiry alert on the same day, 401/403/404/409,
tenant from the token, scope and unlinked visibility, another tenant's rows.
`tests/test_migrations.py`: 0028 up/down and the refused downgrade; 0032's refused downgrade.
`tests/test_violations_extend.py`: the new fields stored, listed and unchanged on a repeat;
an older robot's item; ID-shaped values never stored or logged; a field over its limit; the
company's CR (once, never overwritten, not from an unlinked violation, unreadable);
`unpaid_fine` only on unpaid with a fine, once; `repeat` from 2, once; the first import's
summary and no flood on the next run; summary counts and the filter in scope; another
tenant's robot.

## Security notes
Rules 1 (per-item limits), 3 (scope; unlinked global only), 5 (token hash), 9 (Arabic
details, no item data in logs), 10 (`violation.snapshot` audit row per stored or changed violation, in its transaction), 12 (tests
above). No real violation or license number in the repository.

## Limits
- No case opens for a violation yet (pay the fine, file an objection): the next PR.
- One company row gets one CR. A tenant whose branches belong to several registers under
  one company row keeps the first CR seen; the others are not stored (owner to decide
  whether companies are split or the CR is also kept per violation).
- A violation missing from a later snapshot is kept as it is (not closed).
- No web screen yet; the API is ready (`openapi.json`).
