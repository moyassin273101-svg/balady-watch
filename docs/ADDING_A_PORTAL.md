# Adding a government portal

A portal (Balady, Salama, the Commercial Register, …) is one **Portal Adapter**: a single
Python file in `app/portals/adapters/`. The core (cases, robot runs, the extractor, the
Excel import, the API, the dashboards) reads the adapters through `app.portals` and never
names a portal. Balady (`app/portals/adapters/balady.py`) is the first adapter; copy it.

**Robots vs portals.** Adding a robot (a UiPath Assistant process for a step that already
exists) needs **no code**: an admin adds it from the screen (`/admin/robot-definitions`,
see "Robots from the screen" below). A **new portal** still needs an adapter: its template,
its account and its certificate are code.

`tests/test_portal_adapters.py` defines a fake Salama adapter in the test file only and
runs a whole case on it. That test is the proof that the steps below are enough.

## What an adapter declares

| Field | What it is | Used by |
|---|---|---|
| `key`, `name_ar` | portal id (`salama`) and Arabic name | `portal_accounts.portal`, UI |
| `asset_kind`, `asset_label_ar` | the `assets.kind` it renews and its Arabic label | `GET /asset-kinds`, asset filters, dashboards, alerts |
| `template` | the renewal workflow (`TemplateDef` with `StepDef`s), `template.asset_kind == asset_kind` | cases open at ≤ 90 days on this template |
| `situation_templates` | optional: the templates of the other situations (`trigger="suspended"` / `"cancelled"`): exactly one robot step named after its contract action, then a person's step | the allow-list of `/admin/case-triggers`; the admin links and enables them (`docs/features/case-triggers.md`) |
| `account` | `AccountSpec(key, name_ar, credential_asset)`: the portal login the robots use | `portal_accounts` row (one lock and one queue per account) |
| `robots` | `RobotSpec(key, name_ar, action, step_key, process_name, account_key=None, mode="attended")` per robot: the **defaults**, seeded only when missing, on `account_key` (default: `account`) | `robot_definitions` (then admin-managed), the "تشغيل الروبوت" button |
| `template_versions` | optional other versions of the renewal template (same kind); `template` is the default, a robot may serve a step of any version | `template_def(kind, version)`; the per-tenant choice is PR 4's resolver |
| `extra_accounts` | optional more `AccountSpec`s (e.g. Masar, `portal="masar"`); never created by `ensure_robot_setup`, an admin adds them; their robots are seeded once the tenant has the account | `portal_accounts` |
| `extraction` | `ExtractionSpec(document_name_ar, hints_ar, import_aliases)` | the certificate extraction prompt and the Excel import's type column |
| `nafath_step` | optional key of a `human` step | the "approve Nafath" task: opened for the account's Nafath owner as soon as a robot reports `login_nafath_requested`, closed by that step's `success` (P2.5) |

The registry validates every adapter when it loads (`PortalAdapter.problems()`):
- every `robot` step has a robot;
- a robot serves a `robot` or `agent_check` step of the template;
- each `action` is one of the robot contract's actions (see the limits below);
- kinds, (template kind, version) pairs, account keys (also extra ones) and robot keys are
  unique across adapters.

An invalid adapter stops the platform at the first use with a clear `AdapterError`.

## Steps

1. **Agree the workflow** with the licensing manager: the steps, who does each one, the
   SLA, which steps a robot does, and which need evidence. Write it in `docs/DESIGN.md` §3
   next to Balady's table.
2. **Create `app/portals/adapters/<portal>.py`** with `ADAPTER = PortalAdapter(...)`.
   - Step keys only need to be unique inside the template. Robots are matched per template,
     so `submit_renewal` can exist in several portals.
   - `default_role` must be a role in `app/authz.py`.
   - The Nafath step's role is the fallback; the portal account's Nafath owner gets it.
3. **Robots.** Use the robot contract's actions (`submit_renewal`, `check_status`,
   `verify_payment`, `download_license`), its step names/seq and its callbacks
   (`docs/rpa/BALADY_ROBOT_CONTRACT.md` §2–§6).
   - Build the UiPath process from the REFramework steps in §7, with the portal's own
     selectors.
   - Name the Orchestrator credential asset as in `AccountSpec.credential_asset`.
   - Until the process exists, the robot definitions run the mock robot
     (`RPA_PROVIDER_DEFAULT=mock`).
   - The adapter's `robots` are only the defaults. Once seeded, the rows belong to the
     admins: a changed `RobotSpec` does not overwrite them, and a removed one is not
     deactivated. Change a deployed robot from the screen.
   - Write a short `docs/rpa/<PORTAL>_ROBOT.md` for anything that differs: screens, portal
     status texts for `StatusMap`, error messages.
4. **Extraction.**
   - `document_name_ar`: how the certificate is titled.
   - `hints_ar`: one or two lines that set it apart from similar documents, e.g. which
     number is the license number.
   - `import_aliases`: what people write in the Excel type column.
   - Try a real certificate with `python cli.py add-license <file> --branch <code>`.
5. **Tests.** Copy the Salama test for the new adapter:
   - the whole case;
   - its robot keys in `GET /cases/{id}`;
   - the extraction prompt line.
6. **Deploy.** No migration is needed. On the next daily check (`POST /check` /
   `python cli.py check`) or seed, the platform does the rest:
   - writes the template;
   - creates the portal account and the default robot definitions (missing ones only);
   - opens cases for the kind's assets within 90 days.

   An admin then sets the account's robot operator and Nafath owner
   (`PUT /admin/portal-accounts/<key>`). The operator must hold the `robot_operator` role.
   From the command line, `python cli.py set-robot-operator <email> --account <key>` grants
   the role and sets both people (audited; `--no-nafath-owner` keeps the Nafath owner).
7. **Web.** Nothing is hard-coded. `GET /asset-kinds` lists the kinds, labels and portals
   for filters and forms, and robot steps carry their robot (`robot`, `can_run_robot`).

## Robots from the screen

Admins (permission `robots:manage`) manage the robots without a deploy:

| Endpoint | What |
|---|---|
| `GET /admin/robot-steps` | steps a robot can serve, per adapter template (template, `step_key`, Arabic name, the account, default action): the dropdown |
| `GET /admin/robot-definitions` | every robot, with the last robot version that ran and a contract-version warning |
| `POST /admin/robot-definitions` | add one: `key`, `display_name_ar`, `process_name` (as shown in Assistant / Robot JS), `step_key`, `account_key`, optional `action`; `mode=attended`, `provider=uipath` |
| `PATCH /admin/robot-definitions/{key}` | rename, change the process, activate or deactivate. No delete |

Checks: the step is a robot step of the account's portal template; the account exists;
one process serves one action at most once per tenant; one active robot per step
(deactivate the old one first). Every add and edit is written to `audit_log`.

## Limits: what is still a core change

- **A new robot action** (beyond the four above). It is in the robot contract, the mock
  robot and a DB check constraint (`robot_runs.action`, `robot_definitions.action`).
  This needs a contract version, a migration and the mock.
- **A new step type** (`robot`, `human`, `approval`, `agent_check`), for the same reasons.
- **Dependency rules between kinds** (a Balady license needs a valid Civil Defense
  certificate). These are still in `app/rules.py`. Move them to the adapter when a second
  portal needs one.
- **Changing a template that already has cases.** Bump `template.version` (the stored v1
  stays for its cases). An edited v1 is refused with `TemplateMismatchError`.
