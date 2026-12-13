# Security policy

Balady Watch is a licensing-operations platform for Saudi retail chains. This repository is
public; the platform's deployments and their data are not.

## Reporting a vulnerability

Report it privately through GitHub: the repository's **Security** tab → **Report a
vulnerability** (GitHub private vulnerability reporting). Only the maintainers see the report.

- **Do not open a public issue, pull request or discussion for a security bug**, and do not
  put details in a commit message or a review file: everything in this repository is public.
- Say what is affected (file, endpoint or workflow), how to reproduce it, and the impact you
  expect. A proof of concept helps; test only against your own local stack
  (`scripts/infra.ps1 up`), never against a deployment or other people's data.
- Do not include real customer data, license numbers, tokens or passwords in a report. If you
  came across one, say where it is and nothing more.

You get an answer in the advisory thread. Fixes are developed in a private fork of the
advisory and published with it; please keep the report private until then.

## Supported versions

There are no released versions yet: the project is in development (`0.1.0`) and only the
current `main` branch is supported. A fix lands on `main`; older commits and feature
branches get no fixes.

| Version | Supported |
| --- | --- |
| `main` (latest commit) | yes |
| anything else (older commits, branches, forks) | no |

## Scope

In scope: the code in this repository (API, workers, agent, web app, CI workflows, scripts).
Out of scope: the government portals the platform talks to, third-party services, and
findings that need a secret or an account you were not given.

How the project checks itself (static analysis, dependency rules, the workflow rules for a
public repository) is described in [`docs/SECURITY.md`](docs/SECURITY.md).
