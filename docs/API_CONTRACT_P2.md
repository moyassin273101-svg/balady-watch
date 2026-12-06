# API contract — P2 (Cases & Tasks)

Agreed request from the frontend (`web/`) for **P2 PR 7 (`feat/backend-task-actions`)**,
with the owner's decisions (2026-12-05). The backend implements exactly this shape and
regenerates `openapi.json` in the same PR; `openapi.json` remains the source of truth once
it exists. Data model: `docs/DESIGN.md` §9.

## Conventions

- JSON, UTF-8. Dates `YYYY-MM-DD`, timestamps ISO-8601 UTC.
- Every error has an Arabic `detail` (FastAPI `{"detail": "..."}`).
- Lists: `limit` (default 50, max 200) and `offset` (default 0); the total number of
  matching rows is returned in the **`X-Total-Count`** response header (exposed via CORS).
- Authentication: Keycloak bearer token (P1 PR 3). **P2 filters by tenant only**; filtering
  by the user's branches/regions (Casbin scope) arrives in P3.
- `assignee` is always an object or `null`:
  ```json
  { "id": 12, "name": "أحمد", "email": "officer.ryd001@deraah.test" }
  ```

## Enums (published in `openapi.json`)

| Enum | Values |
|---|---|
| `CaseState` | `open`, `in_progress`, `waiting_human`, `escalated`, `closed`, `cancelled` |
| `TaskState` | `pending`, `assigned`, `submitted`, `checking`, `done`, `rejected`, `escalated`, `cancelled`, `skipped` |
| `TimelineState` | `TaskState` + `upcoming` (timeline only: a template step not reached yet) |
| `StepType` | `robot`, `human`, `approval`, `agent_check` |

## Derived fields

| Field | Rule |
|---|---|
| `ref` | `BW-CASE-` + `cases.id` zero-padded to 6 digits (e.g. `BW-CASE-000123`); computed, not stored |
| `days_left` | `asset.expiry_date − today` (negative when expired) |
| `expiry_date` | the asset's current expiry date (updated by step 9 when the new license is issued) |
| `sla_ratio` | `(now − assigned_at) / (due_at − assigned_at)`; `null` if either is missing. Colors: ≥ 0.5 reminder, ≥ 1.0 overdue, ≥ 1.5 escalated (red) — DESIGN §5 |
| `overdue` | `sla_ratio >= 1` |

## Shared shapes

**CurrentStep**: `{ name, type: StepType, assignee: Assignee | null, due_at }`; `null` when
the case is closed or cancelled.

**Task**
```text
id, step_id, seq, step_name, step_type: StepType, assignee: Assignee|null, state: TaskState,
assigned_at, due_at, completed_by: Assignee|null, completed_at, note,
evidence_file_id, check_result, attempts
```
- `check_result`: the last `agent_check` verdict on this task (object with at least
  `ok: bool` and an Arabic `reason`), or `null`.
- `attempts`: number of submissions that `agent_check` evaluated on **this same task**;
  a rejection does not create a new task row.

## Endpoints

### `GET /cases`
Filters (all optional, combined with AND): `state` (CaseState), `branch_code`, `region`
(region code), `asset_kind`, `assignee_id` (assignee of the current step), `overdue` (bool,
current step), plus `limit`/`offset`. Header: `X-Total-Count`.

Item:
```text
id, ref, asset_id, asset_kind, asset_number, branch_code, branch_name, template_id,
state: CaseState, opened_at, closed_at, expiry_date, days_left, current_step: CurrentStep|null
```

### `GET /cases/{id}`
The same fields as a list item, plus `timeline[]`: **every step of the case's template, in
`seq` order**:
- executed steps (including `robot` and `agent_check`, with `assignee = null`): a full Task;
- steps skipped by `skip_if`: `state = skipped`;
- steps not reached yet: `state = upcoming` and **no `id`** (task-only fields are `null`).

`404` with an Arabic `detail` if the case does not exist in the tenant.

### `GET /me/tasks`
Open tasks assigned to the current user (`assigned`, `rejected`, `escalated`; `submitted`
and `checking` are shown as waiting for verification). Order: **overdue first**, then by
`due_at` ascending. Each item: Task fields plus
`case_id, case_ref, branch_code, asset_kind, days_left, sla_ratio`.

### `POST /tasks/{id}/complete`
Body (both optional): `{ "note": string|null, "evidence_file_id": int|null }`.
- Only for `step_type = human`. Other step types → **409** (Arabic `detail`; approvals use
  their own endpoint).
- Task must be assigned to the caller and in `assigned`/`rejected`/`escalated` → otherwise
  **409** (or **403** if not the assignee).
- Step `requires_evidence` and no `evidence_file_id` → **422**.
- Effect: stores `note`/`evidence_file_id`, sets `state = submitted`, sends the
  `task_completed` signal to the case workflow, and returns the updated Task.
  `agent_check` then moves it to `done` or back to `rejected` (with `check_result.reason`).
  The client refreshes to see the verdict.

### `POST /documents`
`multipart/form-data`: `file` (PDF/image, size limit as `/licenses/upload`), `case_id`,
optional `kind`. Stores the file in S3 and returns `{ id, case_id, kind, filename, uploaded_at }`.
Delivered in PR 7 or the PR before it; `evidence_file_id` refers to this `id`.

## Schema additions this contract needs (DESIGN §9)

- `tasks.assigned_at`, `tasks.note`.
- `regions` and `branches.region_id`: created in **P1 PR 2** (db-alembic) so the `region`
  filter has data.
