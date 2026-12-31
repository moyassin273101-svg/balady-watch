# Balady violations

Status: backend in `feat/backend-violations`, `feat/backend-violations-extend` and
`feat/backend-violation-cases` (the cases); web screen not built yet (request to the
frontend owner).

## Purpose
A daily snapshot robot reads the municipal violations Balady lists for the tenant's
licenses and sends them as they are. The platform stores them, links each to its license,
alerts on new ones and on objection deadlines, and never guesses at a reading it cannot trust.
From a violation or its alert a person opens a case: pay the fine, or object.

## Roles
- Robot: a robot client token (`bwr_`, SHA-256 stored) holding the action
  `balady_violations` (`/admin/robot-clients`). The tenant is the token's.
- Readers: anyone with `assets:read`. A violation linked to a license follows that branch
  (`branch_scope("assets", "read")`); an unlinked one is visible to global scope only.
- Opening a case: `violation_cases:open`, held by the licensing manager and the accountant
  (admin through `*`), on the violation's branch.

## Endpoints
| Route | Guard | Notes |
|---|---|---|
| `POST /api/v1/rpa/batch/balady_violations/snapshot` | robot client token (batch guard) | ≤ 100 items, one verdict per item, idempotent; contract `docs/rpa/SNAPSHOT_CONTRACT.md` |
| `GET /api/v1/violations` | `assets:read` + branch scope | filters `status`, `branch_id`, `needs_review`, `linked`, `invoice_status`, `deadline_within`, `q`; `limit`/`offset`; `X-Total-Count`; order: objection deadline ascending (none last), then id |
| `GET /api/v1/violations/summary` | `assets:read` + branch scope | `open`, `deadline_within_7_days` (trusted deadlines only), `open_fines_total`, `needs_review`, `unpaid_fines`, `unpaid_fines_total`, `repeated`, `unlinked` |
| `GET /api/v1/violations/alerts` | `assets:read` + branch scope | violation alerts, newest first; `topic`, `limit`/`offset`, `X-Total-Count`; `case_actions`: the buttons the alert offers |
| `POST /api/v1/violations/{id}/cases` | `violation_cases:open` + branch scope | body `{"trigger": "unpaid_fine" \| "objection"}`; 201 `{case_id, ref, trigger}`; 404 out of scope; 409 not linked, not in this situation, type disabled, or already running (`code`: `violation_case_running`) |

`case_actions` (on `GET /violations` and on the alerts): `trigger`, `label_ar`, `can_open`
(show the button), `running_case_id` / `running_case_ref` (link to the case instead).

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
  `establishment_name`, `license_type`, `notes`, `raw_status` (all in `ViolationOut`).
  Alert topics `unpaid_fine` and `repeat` need no schema change (`alerts.topic` is free
  text under the unique key). Downgrade refuses while one of the new columns holds a value.
- Migration `0033_violation_cases` (2026-12-31): `cases.violation_id`, set exactly when
  `cases.trigger` is `unpaid_fine` or `objection` (CHECK); one running case per violation and
  situation (`uq_cases_active_violation_trigger`), and the per-license index now covers the
  license's own cases only. `violations.cr_number` replaces `companies.cr_number`: a company
  has several registers, so the number stays on the violation that shows it and is never a
  key. Downgrade refuses while such a case, a link an admin changed or a stored CR exists.
- Readers of license alerts filter `kind = 'license'` (`checks._already_alerted`,
  `renewal`, `outcomes`, `expiry_missing`); the Streamlit alert list uses outer joins.

## Rules (never guess; `app/violation_rules.py`)
Faults stored for review, the faulty field left empty: `shifted_columns` (a date in the fine),
`fine_unreadable`, `date_format` (not `YYYY-MM-DD`), `dates_inconsistent` (deadline before the
detection, more than 90 days after, or detection in the future: often a swapped day and
month), `details_unread`, `license_is_national_id` (never stored or logged),
`status_unknown`, `count_unreadable`. A fault never overwrites a stored value; a clean
reading clears the mark. Duplicates in one call: `duplicate`. Since 2026-12-31 also
`value_is_national_id` (an ID-shaped number anywhere in a text field, `description`,
`municipality` and `regulation_item` included: the field is not stored, not logged, and an
ID stored before that rule is removed at the next reading) and `cr_unreadable` (not 10
digits). A CR is stored only from an item without any fault.

## Alerts (`app/services/violation_alerts.py`)
- First import: one summary alert (total, unlinked, needs review, unpaid fines, repeated),
  updated page by page, plus deadline alerts within 7 days. No `new`, `review`,
  `unpaid_fine` or `repeat` alerts.
- Later runs: one `new` per violation, linked or not; one `review` when a row needs review;
  one `deadline` when an open, trusted deadline is within 7 days. One per (violation,
  topic), enforced by the DB unique key.
- `unpaid_fine` (warn): invoice `unpaid` and a fine above zero. `repeat` (escalate): repeat
  count ≥ 2 (`violation_rules.REPEAT_FROM`). Raised once when a violation comes into the
  state, never on the first import (the summary counts both) and never again for a row that
  was already that way. A row stored before this change that is already unpaid or repeated
  therefore raises no alert: it shows in `GET /violations/summary`.

## Cases (`app/services/violation_cases.py`)
| | Pay the fine | Object |
|---|---|---|
| Trigger / template | `unpaid_fine` / `balady_pay_fine` | `objection` / `balady_file_objection` |
| Offered when | invoice `unpaid` and a fine above zero | status `open` and a stored deadline not past |
| Alert that offers it | `unpaid_fine`, `repeat` | `deadline`, `repeat` |
| The one step | the accountant pays; evidence required; 5 days | the licensing manager objects; evidence required; 3 days, or the end of the deadline's day (Riyadh) when that is sooner |

- **A person opens it, never the platform:** the daily check, a status change and the
  snapshot skip these triggers. The admin can switch each off in `/admin/case-triggers`.
- **On the violation's license:** the case takes its branch, scope and assignee from it, so
  a violation without a current license gets no case (409 with the reason).
- **Repeat count ≥ 2:** the task turns red (`escalated`) and the licensing manager gets the
  escalation email and may finish it; the accountant keeps the payment. The same happens
  once to a running case when a later snapshot raises the count to 2.
- A row marked for review may still get its case: only trusted values are stored, and the
  person decides.
- It is not the license's renewal: `open_case_id`, the status preview and the "no case"
  items of the action list ignore it. A new license version takes the violation and its
  running case along (`case.transfer`).

## Demo
`demo-seed` adds five fake violations (`DEMO-V-1001`…`1005`): linked, one unlinked, one
closed, one needing review.

## Tests
`tests/test_violations_snapshot.py`: happy path, repeat and update, first import, unlinked
alert, duplicates, > 100 items, every fault, good values kept, national ID, review instead
of deadline, one bad item, violation vs expiry alert on the same day, 401/403/404/409,
tenant from the token, scope and unlinked visibility, another tenant's rows.
`tests/test_migrations.py`: 0028 up/down and the refused downgrade; 0032's and 0033's refused
downgrades and the CR's move.
`tests/test_violations_extend.py`: the new fields stored, listed and unchanged on a repeat;
an older robot's item; ID-shaped values never stored or logged, in the free text too; a field
over its limit; the CR per violation (several registers, unlinked, faulty item, unreadable);
`unpaid_fine` only on unpaid with a fine, once; `repeat` from 2, once; the first import's
summary and no flood on the next run; summary counts and the filter in scope; another
tenant's robot.
`tests/test_violation_cases.py`: opened from both alerts; the right role; evidence required;
the deadline caps the due date; repeat at opening and later; every refusal; disabled link;
never opened by the daily check; roles, scope and tenant; two violations of one license; a
new license version; the DB constraints; the email; the template rules.

## Security notes
Rules 1 (per-item limits), 3 (scope; unlinked global only), 5 (token hash), 9 (Arabic
details, no item data in logs), 10 (`violation.snapshot` audit row per stored or changed violation, in its transaction), 12 (tests
above). No real violation or license number in the repository.

## Limits
- The `repeat` alert itself emails nobody: the licensing manager is told once a case is open.
- A case does not close by itself when a snapshot says the fine was paid or the objection
  filed: its person finishes it with the evidence. Nothing stops both cases for one violation.
- A national ID that stays in the portal's text keeps the violation in review, and a row in
  review takes no update of values already stored (e.g. `paid`) and raises no deadline alert.
- `license_no` is refused only when the whole value looks like a national ID: a real license
  number may hold ten digits. The robot sends the license number there and nothing else.
- An ID stored in a description before 2026-12-31 stays until the violation is read again.
- A violation missing from a later snapshot is kept as it is (not closed).
- No web screen yet; the API is ready (`openapi.json`).
