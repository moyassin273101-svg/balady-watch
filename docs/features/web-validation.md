# Web validation (Zod): forms before sending, API answers before rendering

| | |
|---|---|
| Status | built (web) |
| Last updated | 2026-12-14: unknown enum values are shown, not an error (`fix/web-enum-tolerance`); first version 2026-12-13 (`feat/web-zod`) |
| Owners | web: frontend session · the contract (`openapi.json`) and the limits it carries: backend session |
| Design | owner decision 2026-12-13 (Zod validation, "F item 2"); AGENTS.md "API contract" |

## 1. Purpose and user story
A user who types something the API would refuse is told so in Arabic under the field, and
nothing is sent. A screen never renders an API answer that does not have the shape the
contract promises: it shows an error state instead (an error is never an empty list).
The API stays the authority; this is the web's own check on both directions.

## 2. Roles
Every role. Nothing here grants or hides anything.

## 3. API endpoints
No endpoint changed. Every route the web calls is listed in `web/src/lib/api-contract.ts`
with the generated schema of its answer and of its JSON body. `apiFetch` (`web/src/lib/api.ts`)
checks both and refuses a route that is not listed. A route with a JSON body takes JSON
text only: a missing body, an object, a Blob or URLSearchParams is refused before sending;
FormData (the evidence upload) is checked by its caller.

## 4. Data touched
None stored. A mismatch is logged to the browser console as `[api-contract]` with the route
template (`GET /cases/{case_id}`), the field path and what was expected: never a field's
value, an id, a query string or a token (`web/src/lib/contract-log.ts`). A path part that is
not a snake_case field name (an array index, a map key such as an email or a number) is
logged as a placeholder. One exception: a map key that is itself a plain lowercase word
cannot be told from a field name and is logged as written.

An enum value the web does not know is logged once per route, field and value as
`[api-contract] unknown enum value` (a warning): the value itself when it reads like a code
(`under_review`), otherwise a placeholder.

## 5. UI screens and states
| Where | Check | What the user sees |
|---|---|---|
| Task note («تم التنفيذ», hand-off, approve/reject) | 2000 characters; reason mandatory for a hand-off and for a rejection | the reason under the note; the button stays disabled |
| Evidence file | PDF, JPEG, PNG or WEBP by its type; 10 MB; kind `evidence` | the message beside the picker; the file is not kept |
| Robot definition (admin) | key pattern, required fields, names 200 / 128, keys 64, action from the list | the message under each field; no request |
| Assets search | 100 characters | the message under the search box; no request until it fits |
| Cases and assets filters | published states, lengths and ranges of the query | an invalid value sends nothing (error state) |
| Email task link | token 1 to 200 characters, checked on the link page before sending | no token: «الرابط غير مكتمل…»; too long: «الرابط غير صالح: رمز المهمة فيه ليس بالصيغة الصحيحة…» |
| Any screen, enum value the web does not know (a new case state, task state, step type, run status, agent decision) | accepted as sent when it is a text code of at most 64 characters; everything else in the answer stays strict | the screen as usual; the value itself is the label, in the neutral style (grey badge or icon); the cases board gets a column for it; logged once |
| Any screen, answer not matching the contract | missing or wrongly typed field anywhere in the answer | the screen's error state with «تعذّر عرض البيانات لأن استجابة الخادم لا تطابق ما يتوقعه التطبيق…» and «إعادة المحاولة»; panels (agent steps, robot runs) show it in the panel |
| Any screen, answer with fields the web does not know | accepted; the unknown fields are dropped | the screen as usual |
| Live agent step (stream event) not matching | the event is ignored | nothing (the next refetch brings the step) |

Schemas for the user and role forms (`userCreateForm`, `grantCreateForm`) exist and are
tested; there is no form yet (P4).

## 6. Tests that prove it
- `web/src/schemas/forms.test.ts`: valid and invalid values of every form schema, the limits
  against the generated schemas, Arabic text for every message key.
- `web/src/lib/api-contract.test.ts`: the table names only routes of `openapi.json`; an answer
  with a missing, null or wrongly typed field, another shape or no body is refused with the
  Arabic message; extra fields are accepted; one bad item refuses the list; the log holds no
  value; an unlisted route is refused; a body that does not fit is not sent.
- `web/src/lib/enum-tolerance.test.ts`: an unknown enum value is kept (also nullable and in
  an array) and logged once; a missing field, a wrong type, null, an empty or long text
  beside it is still refused; an unknown value in a body the web sends is not sent; a
  non-text body of a JSON route is refused; the board's extra column.
- `web/src/lib/task-links.test.ts`: a token over 200 characters gets its message, no request.
- `web/src/providers/hybrid-data-provider.test.ts`: invalid filters send nothing; malformed
  case list, case detail and dashboard summary are errors.
- `web/src/schemas/generated.test.ts`: the committed schemas equal what the generator writes
  from `openapi.json` (fails in CI when the contract changes without `pnpm run gen:zod`).
- `robot-form.test.ts`, `human-tasks.test.ts`, `evidence.test.ts`, `agent-steps.test.ts`.

## 7. Security notes
- Client checks are a convenience and a second look, not a control: the API validates every
  value and authorizes every request on its own.
- No value, personal detail or token is logged on a mismatch (§4, tested).
- The generator runs at development time only; nothing of it reaches the browser. The
  generated file is committed and reviewed like code.

## 8. Known limits and follow-ups
- Where the limits come from: `web/src/schemas/generated/zod.gen.ts` (from `openapi.json`).
  What the contract does not carry is in one file, `web/src/schemas/forms.ts`, each with the
  backend code it mirrors: the robot key pattern, the upload size, types and kinds, the
  email pattern, the grant scope rule, the mandatory reasons. If the backend changes one of
  those, that file must follow (backend: say so in the PR).
- A new endpoint: `pnpm run gen:api` and `pnpm run gen:zod` in `web/`, then one line in
  `api-contract.ts` when a screen calls it.
- An enum value the web does not know is shown under the API's own code (not Arabic) until
  the schemas are regenerated and a label is added to `ar.json`; the console warning says
  which. Logic that depends on a state treats an unknown one as "none of the known": a case
  in an unknown state is not counted as active, a robot run in one is not polled. Enum
  values used as map keys, values inside a union and fixed single values (literals such as
  an event name) are not covered (still a mismatch).
  Asset `status` and `kind` are plain text in the contract and were never affected.
- The file's type is the browser's (`File.type`); the API decides by the file's first bytes.
- The stream's `task` and `case` events are not schema-checked (they only trigger a refetch).

## 9. Browser check (2026-12-13)
Local demo stack, production build, `licensing.manager`.
- Every screen and all 13 cases load with no contract mismatch.
- Assets search, 101 characters: «نص البحث أطول من الحدّ المسموح (100 حرفًا).» under the
  field, no request; then `RYD`: one `GET /assets?q=RYD…`, rows shown.
- Hand-off task: «اكتب سبب القرار قبل إغلاق المهمة.» under the note, button disabled, no
  request; with a reason the message goes and the button is enabled (not submitted, to
  leave the demo data as it was).
- Forced malformed answers: a case list item without `state` and with a text `days_left`,
  and a case detail whose `timeline` is text: the error state, not an empty board. A case
  detail with two unknown fields renders normally.

Screenshots (`docs/features/web-validation/`): `01-search-too-long-message`,
`02-search-valid`, `03-task-reason-required`, `04-task-reason-valid`,
`05-malformed-cases-error-state`, `06-malformed-case-detail-error-state` (`.png`).

### 2026-12-14 (`fix/web-enum-tolerance`)
Same stack and user; answers changed in the browser only (no data written).
- Two cases answered with the state `on_hold`: the board shows a column «on_hold» with both
  cards, no error state (`web-validation/07-unknown-case-state-list.png`).
- A case answered with the state `on_hold`, a task state `paused` and a step type
  `inspection`: the page renders, the values are their own labels, the step has the neutral
  icon (`08-unknown-states-case-detail.png`). Console: one warning per route, field and value.
- `/tasks/open` with a 201-character token: «الرابط غير صالح…», no request to
  `/task-links/resolve` (`09-link-token-too-long.png`).
