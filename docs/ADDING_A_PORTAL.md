# Adding a government portal

A portal (Balady, Salama, the Commercial Register, …) is one **Portal Adapter**: a single
Python file in `app/portals/adapters/`. The core (cases, robot runs, the extractor, the
Excel import, the API, the dashboards) reads the adapters through `app.portals` and never
names a portal. Balady (`app/portals/adapters/balady.py`) is the first adapter; copy it.

`tests/test_portal_adapters.py` defines a fake Salama adapter in the test file only and
runs a whole case on it. That test is the proof that the steps below are enough.

## What an adapter declares

| Field | What it is | Used by |
|---|---|---|
| `key`, `name_ar` | portal id (`salama`) and Arabic name | `portal_accounts.portal`, UI |
| `asset_kind`, `asset_label_ar` | the `assets.kind` it renews and its Arabic label | `GET /asset-kinds`, asset filters, dashboards, alerts |
| `template` | the renewal workflow (`TemplateDef` with `StepDef`s), `template.asset_kind == asset_kind` | cases open at ≤ 90 days on this template |
| `account` | `AccountSpec(key, name_ar, credential_asset)`: the portal login the robots use | `portal_accounts` row (one lock and one queue per account) |
| `robots` | `RobotSpec(key, name_ar, action, step_key, process_name)` per robot | `robot_definitions`, the "تشغيل الروبوت" button |
| `extraction` | `ExtractionSpec(document_name_ar, hints_ar, import_aliases)` | the certificate extraction prompt and the Excel import's type column |

The registry validates every adapter when it loads (`PortalAdapter.problems()`):
- every `robot` step has a robot;
- a robot serves a `robot` or `agent_check` step of the template;
- each `action` is one of the robot contract's actions (see the limits below);
- kinds, template kinds, account keys and robot keys are unique across adapters.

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
   - creates the portal account and robot definitions;
   - opens cases for the kind's assets within 90 days.

   An admin then sets the account's robot operator and Nafath owner
   (`PUT /admin/portal-accounts/<key>`). The operator must hold the `robot_operator` role.
7. **Web.** Nothing is hard-coded. `GET /asset-kinds` lists the kinds, labels and portals
   for filters and forms, and robot steps carry their robot (`robot`, `can_run_robot`).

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
