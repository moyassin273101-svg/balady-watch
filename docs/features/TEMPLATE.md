# <Feature name>

<!-- Copy to docs/features/<feature>.md (kebab-case) and add a row to README.md.
     Skill: feature-handoff. Facts only, each with its source. English. No customer data,
     real license numbers, tokens or screenshots with them: the repository is public.
     Delete these comments when the section is filled. -->

| | |
|---|---|
| Status | <!-- built / backend only / in progress --> |
| Last updated | <!-- date, PR --> |
| Owners | backend: <!-- session --> · web: <!-- session --> |
| Design | <!-- docs/DESIGN.md section, docs/API_CONTRACT_P2.md section, decisions --> |

## 1. Purpose and user story
<!-- Who needs it and what they get. One or two user stories:
     "As a <role>, I <do what>, so that <result>." What is out of scope. -->

## 2. Roles
<!-- From app/authz.py POLICY, exactly. One row per role that can reach the feature;
     say what each one sees and may do. Name roles that are refused when that matters. -->

| Role | Permissions used (`resource:action`) | Sees | May do |
|---|---|---|---|
| | | | |

## 3. API endpoints
<!-- /api/v1 paths. Schema names from api/schemas*.py, not copies of them. -->

| Method and path | Guard | Request (params / body schema) | Response schema | Notes |
|---|---|---|---|---|
| | | | | |

**Errors**

| Status | When | `detail` |
|---|---|---|
| 401 | no, bad or expired token | |
| 403 | the role lacks the action; suspended account | |
| 404 | missing, or outside the caller's branch scope or tenant | |
| 422 | invalid parameter or body | |
| 429 | rate limit; `Retry-After` header | |

## 4. Data touched
<!-- Tables read and written; how tenant_id and branch scope are applied; migrations;
     audit actions written (docs/AUDIT.md) and events emitted for the live panel. -->

| Table | Read / write | Scope applied | Audit action |
|---|---|---|---|
| | | | |

## 5. UI screens and states
<!-- Route and files in web/src. What each state shows, with the Arabic text. Which actions
     appear and for whom (the API decides; the UI only follows flags it is given).
     Backend-only PR: "web: to be filled by the frontend session". -->

| State | What the user sees |
|---|---|
| Loading | |
| Empty | |
| Error (network / 5xx) | |
| 403 | |
| 404 | |

## 6. Tests that prove it
<!-- File and test names: behavior, every role (authz matrix), scope, web tests. -->

| What | Test |
|---|---|
| | |

## 7. Security notes
<!-- IDOR/BOLA: which test proves another branch or tenant gets a 404. Rate limits. Secrets
     and tokens. Uploads. Input limits. What is logged and audited. -->

## 8. Known limits and follow-ups
<!-- What it does not do yet, open owner decisions, follow-up PRs. -->
