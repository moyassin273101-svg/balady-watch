---
name: feature-handoff
description: Every feature PR adds or updates docs/features/<feature>.md from the template (purpose, roles, endpoints, data, UI states, tests, security notes, limits) and links it in the PR; use when building or changing a user-facing feature, backend or web.
---

# Feature handoff (`docs/features/<feature>.md`)

One file per feature, so the other session, a reviewer or a new agent can pick the feature up
without reading the whole diff. Index and rules: `docs/features/README.md`. Template:
`docs/features/TEMPLATE.md`. Example: `docs/features/case-detail.md`.

## When
- A PR that adds a feature, or changes what a feature does, who may use it, its endpoints,
  its data or its screens. Backend and web PRs both: each session updates its own sections
  of the same file.
- Not for refactors, fixes that change no behavior, tooling or docs PRs: write
  "Feature handoff: N/A (<why>)" in the PR.

## Steps
1. Pick the file: an existing `docs/features/<feature>.md`, or copy `TEMPLATE.md` to a new
   kebab-case name and add a row to `docs/features/README.md`.
2. Fill every section from the code, not from memory. Each claim names where it comes from
   (a file, a schema name, a test):
   - **Purpose and user story**: who needs it and what they get.
   - **Roles**: the roles allowed, exactly as `app/authz.py` POLICY grants them, and what
     each one sees or may do. Write the `resource:action` pairs.
   - **API endpoints**: method and `/api/v1` path, guard, request and response schema names
     (`api/schemas*.py`), and the errors: 401, 403, 404 (out of scope = 404), 422, 429.
   - **Data touched**: tables, how tenant and branch scope are applied, and the audit
     actions written (`docs/AUDIT.md`).
   - **UI screens and states**: route, what each state shows (loading, empty, error, 403,
     404), which actions appear for whom. The backend session writes "web: to be filled by
     the frontend session" when the screen is not built yet.
   - **Tests that prove it**: file and test names for the behavior, the roles and the scope.
   - **Security notes**: IDOR/BOLA checks (which test proves another branch or tenant gets a
     404), rate limits, secrets and tokens, uploads.
   - **Known limits and follow-ups**.
3. Check it against the code once more: a wrong handoff is worse than none.
4. Link it in the PR template ("Feature handoff" line). Reviewers flag a feature PR without
   the file, or with a section that contradicts the diff (`docs/REVIEW_CHECKLIST.md` §10).

## Rules
- English, short, facts only. No customer data, real license numbers, tokens or screenshots
  with them: the repository is public.
- Do not copy `openapi.json` into the file: name the schemas and paths.
- An unfixed weakness is not written here in exploitable detail: fix it, or report it
  through `SECURITY.md`.
- The file is updated in the same PR as the change, never "later".
