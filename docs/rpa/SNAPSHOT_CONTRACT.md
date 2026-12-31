# Snapshot robot contract (Balady violations)

Contract version: **`1`**. Status: implemented in `feat/backend-violations`; the fields of
2026-12-31 (`invoice_no`, `establishment_name`, `license_type`, `notes`, `raw_status`,
`cr_number`) were added in `feat/backend-violations-extend`. They are optional, so the
version stays `1`: a robot that does not send them keeps working, and what is stored stays.

A **snapshot** robot reads a list from a portal and sends what it saw, as it is, once a day.
It claims no work and changes nothing on the portal. The first snapshot action is
`balady_violations`: the municipal violations listed on Balady for the tenant's licenses.

The platform never guesses: a row it cannot trust is stored **for review** and never
overwrites a value it already trusts.

## 1. Authentication

`Authorization: Bearer bwr_...`: a robot client token (`robot_clients`, SHA-256 stored), the
same as the Masar batch robots (`MASAR_ROBOT_CONTRACT.md` §1). The token must hold the action
`balady_violations`. The **tenant comes from the token only**; nothing in the body names a
tenant. Bad, revoked or expired token: 401; a token without the action: 403; an unknown
action: 404. The process reads the token from its Orchestrator Credential asset.

## 2. Routes

| Route | What |
|---|---|
| `GET /api/v1/rpa/batch/balady_violations/check` | the token and action before the run (existing route) |
| `POST /api/v1/rpa/batch/balady_violations/snapshot` | one page of the day's list (this contract) |

Send the list in pages of **at most 100 items**. A run that finds no violation sends one
call with an empty `items` list, so the run is counted (the first run is the first import). Any number of calls per run; send each page
again after a timeout or a 5xx: the call is idempotent.

## 3. Request

```json
{
  "contract_version": "1",
  "run_key": "2026-12-24",
  "robot_version": "1.0.0",
  "items": [
    {
      "violation_no": "V-2026-000123",
      "description": "عدم تجديد اللوحة",
      "detected_on": "2026-12-20",
      "license_no": "B-100",
      "municipality": "بلدية العليا",
      "regulation_item": "3/2",
      "repeat_count": 1,
      "units": 1,
      "objection_deadline": "2027-01-19",
      "status": "open",
      "fine_amount": "1500.00",
      "invoice_status": "unpaid",
      "invoice_no": "INV-2026-0042",
      "establishment_name": "مؤسسة تجريبية",
      "license_type": "رخصة تجارية",
      "notes": "ملاحظة المراقب",
      "raw_status": "معتمدة - مقبولة",
      "cr_number": "7000000000",
      "details_read": true
    }
  ]
}
```

- `run_key` (1–64): the robot's run id, for the log and audit; not a key of the data.
- `violation_no` (required, `[A-Za-z0-9/-]`, 1–64): the portal's number; unique per tenant.
- Dates: **`YYYY-MM-DD` only**, as the portal shows them converted to Gregorian. Any other
  shape is not read (review).
- `fine_amount`: a decimal number (string or number), 0–10,000,000.
- `status`: `open | objected | closed`; `invoice_status`: `unpaid | paid | none`.
- `repeat_count`, `units`: integers 0–9999.
- `details_read`: `false` when the robot could not open the violation's details.
- `invoice_no`, `establishment_name`, `license_type`, `notes`, `raw_status` (all optional):
  text, stored as sent. `raw_status` is the portal's own wording of the status; the robot
  still maps it to `status`. **One value per field**: never the whole details panel in one
  field, and `regulation_item` as text (`"3/2"`), never a date.
- `cr_number` (optional): the Commercial Register number, a **string of exactly 10 ASCII
  digits**: the register shown on this violation. It is never used to find a branch (one CR
  covers several branches, a company has several CRs): see §4 "Commercial Register".
- Text limits: `description` 2000, `municipality` 200, `regulation_item` 500,
  `license_no` 64, `invoice_no` 64, `establishment_name` 200, `license_type` 100,
  `notes` 2000, `raw_status` 100. Unknown fields at the top level of the request: 422 for the whole call; an
  item's unknown fields are ignored (each item gets its own verdict).

## 4. Rules (never guess)

Each item is checked on its own. A **fault** keeps the item but stores it for review
(`needs_review` with the reason); the faulty field is not stored.

| Fault (known robot errors) | Reason code | What is stored |
|---|---|---|
| a date in `fine_amount` (shifted columns) | `shifted_columns` | no fine |
| `fine_amount` not a number or out of range | `fine_unreadable` | no fine |
| a date not `YYYY-MM-DD` | `date_format` | not that date |
| `objection_deadline` before `detected_on`, more than 90 days after it, or `detected_on` in the future (often a swapped day and month) | `dates_inconsistent` | neither date |
| `details_read: false` or an empty description | `details_unread` | no description |
| `license_no` that looks like a national ID (10 digits starting with 1 or 2) | `license_is_national_id` | **nothing of it**, never logged |
| an unknown `status` or `invoice_status` | `status_unknown` | not that field |
| `description`, `municipality`, `regulation_item`, `invoice_no`, `establishment_name`, `license_type`, `notes` or `raw_status` with a number that looks like a national ID anywhere in it (10 digits starting with 1 or 2, in any digits); the last five also when the value is only a number in non-ASCII digits | `value_is_national_id` | **nothing of it**, never logged |
| `cr_number` that is not a string of 10 ASCII digits (whatever its length) | `cr_unreadable` | no CR |

- **Good values win:** an item with a fault never overwrites a value already stored; it only
  fills fields that are empty and updates `last_seen_at`. A clean item updates every field
  and clears the review mark.
- **Duplicates:** the same `violation_no` twice in one call: the second is `duplicate` and
  nothing of it is stored.
- **Link:** the violation is linked to the tenant's current license with that number
  (`assets.number`), or to the license that replaced the archived one with that number; no match, or several current licenses with that number: stored
  unlinked (visible only to global scope).
- **Commercial Register:** a readable `cr_number` of an item **without any fault** is stored
  on the violation (`violations.cr_number`), linked or not. The national-ID shape overlaps
  the CR's (a CR may start with 1 or 2), so this one field is read as what the robot says it
  is: the robot sends the portal's Commercial Register field here and nothing else.
- **A national ID already stored** in `description`, `municipality` or `regulation_item`
  (before 2026-12-31) is removed the next time the violation is read.
- **Dates as a pair:** a new detection date and a stored deadline (or the other way round)
  that disagree are a `dates_inconsistent` fault; neither new date is stored.

## 5. Response (HTTP 200, one verdict per item, in order)

```json
{"items": [{"violation_no": "V-2026-000123", "verdict": "created"}]}
```

| Verdict | Meaning |
|---|---|
| `created` | new violation stored |
| `updated` | a stored violation changed |
| `unchanged` | the same as stored (a repeated page) |
| `needs_review` | stored or kept with a fault; `detail` gives the reason codes |
| `duplicate` | the number appeared earlier in the same call; nothing stored |
| `invalid` | not stored (no or bad `violation_no`, a text over its limit); `detail` in Arabic |

Each item is its own transaction: one bad item never drops the others. `contract_version`
other than `1`: 409 `ROBOT_CONTRACT_MISMATCH`, nothing stored.

## 6. What the platform does with it

- The first import (the tenant's first run): one summary alert (total, unlinked, needs
  review) and the objection deadlines within 7 days; nothing else.
- From the second run: one alert per new violation, linked or not; one when a row needs
  review; one when an open, trusted objection deadline is within 7 days. Once per violation
  and topic (a DB unique key).
- **Unpaid fine** (`unpaid_fine`, level warn): `invoice_status` is `unpaid` and
  `fine_amount` is above zero. **Repeat** (`repeat`, level escalate): `repeat_count` is 2 or
  more. Each is raised once, when a violation comes into that state (first seen that way,
  or changed to it), from the second run on. The first import raises neither: its summary
  alert counts them, and they do not alert on later runs while they stay as they were.
- `GET /api/v1/violations` (filters, paging, `X-Total-Count`, branch scope) and `GET
  /api/v1/violations/summary` (open, objection deadline within 7 days, total fines of open
  violations, needs review, unpaid fines and their total, repeated, unlinked). The list
  also filters by `invoice_status`.
- A person may open a case from a violation or its alert (pay the fine, object):
  `docs/features/violations.md`. The snapshot opens and closes none; a repeat count that
  reaches 2 escalates the violation's running cases.
- A violation missing from a later snapshot is not deleted or closed.
