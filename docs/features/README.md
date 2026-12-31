# Feature handoff files

One file per feature: what it is for, who may use it, its endpoints, data, screens, tests and
security notes. It lets the other session (backend or frontend), a reviewer or a new agent
pick a feature up without reading its whole history.

- **Every feature PR adds or updates the feature's file** in the same PR, and links it in the
  PR template ("Feature handoff"). How: skill `feature-handoff`
  (`.claude/skills/feature-handoff/SKILL.md`). Start from [`TEMPLATE.md`](TEMPLATE.md).
- Reviewers flag a feature PR without it, or with a file that contradicts the diff
  (`docs/REVIEW_CHECKLIST.md` §10).
- The backend session writes the API, data and backend-test sections; the frontend session
  writes the UI sections of the same file from its own branch.
- Facts only, each with its source (file, schema or test name). The code and `openapi.json`
  win when they differ: fix the file in the PR that notices.
- The repository is public: no customer data, real license numbers, tokens, or exploitable
  detail of an unfixed weakness (report those through `SECURITY.md`).

## Index

| Feature | File | Screens | Main endpoints | Last updated |
|---|---|---|---|---|
| License intake (certificate upload with review, versions, suspended / cancelled, documents, Excel import) | [`license-intake.md`](license-intake.md) | built (backend and web) | `POST /api/v1/licenses/extract`, `POST /api/v1/licenses/drafts/{draft_id}/confirm`, `POST /api/v1/assets/{asset_id}/status`, `GET /api/v1/assets/{asset_id}/status-preview`, `GET /api/v1/assets/{asset_id}/documents`, `POST /api/v1/imports/licenses`, `POST /api/v1/imports/{import_id}/commit` | 2026-12-17 |
| License dashboard API (bands, grouped counts, action list) | [`license-dashboard-api.md`](license-dashboard-api.md) | web: #97 (interim source) | `GET /api/v1/dashboard/licenses`, `GET /api/v1/dashboard/actions`, `GET /api/v1/assets?band=` | 2026-12-15 |
| Branches (list with filters, branch page with details and licenses; add, edit, deactivate; master sheet import) | [`branches.md`](branches.md) | `/branches`, `/branches/[id]`, `/branches/import` (web) | `GET /api/v1/branches/details`, `GET /api/v1/branches/{branch_id}`, `POST /api/v1/branches`, `PATCH /api/v1/branches/{branch_id}`, `POST /api/v1/imports/master`, `POST /api/v1/imports/master/{import_id}/commit` | 2026-12-17 |
| Activity log (admin: who did what and when, with filters) | [`audit-log.md`](audit-log.md) | `/audit` | `GET /api/v1/admin/audit-log` | 2026-12-15 |
| Demo: the robot operator's run button; `/robots` connection panel (spec); the linked situation robots | [`demo-robots.md`](demo-robots.md) | web: panel not built (spec §5) | none (demo data) | 2026-12-17 |
| License dashboard (status bands, by region and kind, action list) | [`license-dashboard.md`](license-dashboard.md) | `/dashboard` (web) | `GET /api/v1/dashboard/licenses`, `GET /api/v1/dashboard/actions`, `GET /api/v1/assets?band=&region=` | 2026-12-16 |
| Case triggers (admin links each license situation to a case template and a robot) | [`case-triggers.md`](case-triggers.md) | built (backend and web) | `GET /api/v1/admin/case-triggers`, `PATCH /api/v1/admin/case-triggers/{trigger_id}` | 2026-12-14 |
| Case detail (one renewal case: timeline, tasks, agent activity, robot runs, live updates) | [`case-detail.md`](case-detail.md) | `/cases/[id]` | `GET /api/v1/cases/{case_id}` and its three related reads | 2026-12-13 (backfilled) |
| Web session (sign-in, tokens in memory only, silent sign-in after a reload, sign-out) | [`web-session.md`](web-session.md) | sign-in screen, `/auth/callback`, `/auth/silent-callback` | Keycloak only (no platform endpoint) | 2026-12-13 |
| Web validation (Zod: forms before sending, API answers before rendering) | [`web-validation.md`](web-validation.md) | every form and every screen that shows API data | none changed (schemas generated from `openapi.json`) | 2026-12-13 |
| Balady renewal v3: the robot submits first, the dependency guard, the status «قيد التجديد» | [`renewal-submit-first.md`](renewal-submit-first.md) | none (the band and status come from the contract) | `GET /api/v1/dashboard/licenses` (band `in_renewal`), `GET /api/v1/assets?band=in_renewal` | 2026-12-19 |
| Balady renewal v4 (design): Masar clearance before the submission, step outcomes, batch robots | [`renewal-v4-design.md`](renewal-v4-design.md) | design; built from PR 4a ([`renewal-v4.md`](renewal-v4.md)) | `/api/v1/rpa/batch/...` | 2026-12-22 |
| Balady renewal as 12 fixed stages (design, v5): statuses, proof per stage, 5-day document deadline, upload links | [`renewal-stages-design.md`](renewal-stages-design.md) | design; owner answers 2026-12-23 | - | 2026-12-23 |
| Balady renewal v4: per-tenant switch, Masar steps, waiting stages (PR 4a); manual reply, closure decision, Masar task fields (PR 4b) | [`renewal-v4.md`](renewal-v4.md) | `/admin/renewal-versions`; the waiting text, the closure decision and the branch confirm on `/cases/[id]` and `/tasks`; the manual reply and the outcomes on `/cases/[id]` only (web PRs (a), (b)) | `GET/PUT /api/v1/admin/renewal-versions`, `POST /api/v1/tasks/{task_id}/masar-reply`, `POST /api/v1/tasks/{task_id}/closure-decision`, `TaskOut.waiting_ar` / `waiting_for` | 2026-12-22 |
| Web polish: page names in the tab title, who completed a timeline step, robot account hint and step/account warning | [`web-polish.md`](web-polish.md) | every tab; `/cases/[id]`, `/admin/robots` (web) | none (reads `GET /api/v1/cases/{case_id}`, `GET /api/v1/admin/robot-steps`) | 2026-12-21 |
| Masar batch robots: work claims, per-item results, Masar requests (renewal v4 §c, §d, §j.1–4, PRs 3a–3c: opening requests, reading replies, mock robot, confirm-branch) | [`masar-batch.md`](masar-batch.md) | backend; web: robot form account select, confirm-branch on `/tasks` and `/cases/[id]`; no template uses it until PR 4 | `POST /api/v1/rpa/batch/{action}/work`, `POST /api/v1/rpa/batch/{action}/results`, `POST /api/v1/tasks/{task_id}/masar-branch`, `GET /api/v1/admin/portal-accounts` | 2026-12-21 |
| Deraah brand: theme tokens, Readex Pro, logo and icon, top bar, sign-in screen, dashboard layout, status badges, buttons and cards on every screen | [`deraah-brand.md`](deraah-brand.md) | every screen (web) | none (look only) | 2026-12-20 |
| Robot clients: tokens of the daily batch robots, `/rpa/batch/{action}` guard (renewal v4 §g, PR 2) | [`robot-clients.md`](robot-clients.md) | built: backend, and web `/admin/robot-clients` (2026-12-21) | `GET/POST /api/v1/admin/robot-clients`, `POST .../{key}/rotate`, `POST .../{key}/revoke`, `GET /api/v1/rpa/batch/{action}/check` | 2026-12-21 |
| Expiry calendar: a month of licenses by expiry day, with filters and the day's list | [`expiry-calendar.md`](expiry-calendar.md) | `/calendar` (web) | `GET /api/v1/assets` (no API change) | 2026-12-22 |
| Step outcomes: a finished step's outcome chooses the next step (renewal v4 §b, PR 1) | [`step-outcomes.md`](step-outcomes.md) | backend only; no template uses it yet | `POST /api/v1/tasks/{task_id}/complete` (`outcome`), `GET /api/v1/cases/{case_id}` (`outcome`, timeline `outcomes`/`outcome`) | 2026-12-20 |
| Balady violations: the daily snapshot robot, alerts, list and summary; pay-fine and objection cases | [`violations.md`](violations.md) | backend; web screen not built | `POST /api/v1/rpa/batch/balady_violations/snapshot`, `GET /api/v1/violations`, `GET /api/v1/violations/summary`, `GET /api/v1/violations/alerts`, `POST /api/v1/violations/{id}/cases` | 2026-12-31 |
| Balady renewal v5: 12 stages with a status and a proof each, per-tenant switch, stage 3 by hand | [`renewal-v5-stages.md`](renewal-v5-stages.md) | backend; web: the stage-11 date in the task form, stage screens not built | `GET /api/v1/cases/{case_id}` (`stages`, `stage_total`, `current_stage`), `GET /api/v1/cases` (`stage`), `POST /api/v1/tasks/{task_id}/portal-submission`, `POST /api/v1/tasks/{task_id}/proof-recheck`, `PUT /api/v1/admin/renewal-versions/{kind}` (5) | 2026-12-27 |
| Robot console MVP: one robot PC picks up ready runs and starts them | [`robot-console.md`](robot-console.md) | backend; `/robot-console` (web); admin screen not built | `GET /api/v1/rpa/console/config`, `GET /api/v1/rpa/console/stream`, `POST /api/v1/rpa/console/runs/{run_id}/reserve`, `POST /api/v1/rpa/console/heartbeat` | 2026-12-27 |
| Robot console local test: the device role and one ready run from the CLI (development only) | [`robot-console-test.md`](robot-console-test.md) | CLI `set-console-operator`, `console-test-run` | none (no API change) | 2026-12-27 |

Features built before this rule (2026-12-13) get their file the next time a PR changes them:
cases list, assets and dashboard summary, my tasks and approvals, document upload, robot
runs and the robot registry, users and roles, audit log, license upload and import.
