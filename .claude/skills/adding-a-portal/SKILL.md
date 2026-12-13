---
name: adding-a-portal
description: Add a government portal (a new asset kind with its renewal template, portal account, robots and extraction hints) as one Portal Adapter file under app/portals/adapters/, without touching the core.
---

# Adding a portal

Full guide: `docs/ADDING_A_PORTAL.md`. The core reads `app.portals`, never a portal name: a
new portal is one adapter file plus its tests. If you find yourself writing a portal's name
in `app/services/`, `api/` or `workflows/`, stop: that is a core change (see "Limits" in the
guide) and needs the owner's word.

## Steps (short form)
1. **Workflow agreed** with the licensing manager (steps, who, SLA, robot steps, evidence);
   written in `docs/DESIGN.md` §3.
2. **`app/portals/adapters/<portal>.py`** with `ADAPTER = PortalAdapter(...)`: asset kind and
   Arabic label, the template (`StepDef`/`TemplateDef` from `app/templates.py`), the portal
   account, default robots, extraction hints. `default_role` must be a role in
   `app/authz.py`.
3. **Robots:** the robot contract's actions, step names and callbacks
   (`docs/rpa/BALADY_ROBOT_CONTRACT.md`). Until the UiPath process exists the definitions run
   the mock robot. Seeded robot rows belong to the admins: the adapter never overwrites them.
4. **Extraction:** `document_name_ar`, `hints_ar`, `import_aliases`; try a certificate with
   `python cli.py add-license <file> --branch <code>` (an invented or redacted one: never
   commit a real certificate).
5. **Tests:** copy the Salama adapter test: the whole case, its robot keys in
   `GET /cases/{id}`, the extraction prompt line.
6. **Deploy:** no migration. The next daily check or seed writes the template, creates the
   account and the missing default robots, and opens cases within 90 days. An admin sets the
   account's robot operator and Nafath owner (`python cli.py set-robot-operator <email>
   --account <key>`).
7. **Web:** nothing hard-coded; `GET /asset-kinds` lists kinds, labels and portals.

## Also
- User text in the adapter (labels, step names) is Modern Standard Arabic.
- Add the portal to `docs/features/` when it brings a user-visible feature (skill
  `feature-handoff`), and a line to `docs/LAYOUT.md`.
- The agent's tools stay the five in `agents/renewal/tools.py`: a portal never adds one.
