# Vetting a dependency (rule 11)

AGENTS.md "Security non-negotiables", rule 11: **vet a dependency before adding it.** A new
package runs with the API's rights, on the robot operator's machine or in every user's
browser; one compromised or abandoned package is a supply-chain incident.

## When this applies
Any PR that adds a **direct** dependency: a new requirement in `pyproject.toml`
(`dependencies` or any extra) or a new package in `web/package.json` (any dependency kind)
or among the direct dependencies of a `pnpm-lock.yaml` (`web/` or the repo root; its `importers`).
A version bump of an existing package is not a new dependency (Dependabot, `scripts/
dependabot_gate.py`). Transitive packages are checked by `pip-audit` and `pnpm audit` in the
Security workflow (`docs/SECURITY.md`). Other manifests (Dockerfiles, compose images, GitHub
Actions) are out of scope for this check: Dependabot, trivy and checkov cover them.

`web/` uses pnpm (`web/pnpm-lock.yaml`) and only pnpm: a `package-lock.json` anywhere in a
PR's tree fails this check (nothing vets or audits an npm lockfile; delete it and run
`pnpm install`), and the Dependabot gate refuses one by name. Switching the lockfile type (as npm → pnpm did in #73)
with the same direct dependencies is not a new
dependency: each manifest is compared with its own copy in the base branch, and a
`pnpm-lock.yaml` the base does not have is compared with the direct packages the base
already had. A package added together with the switch is still new.

**Owner-installed tools are not dependencies.** The CodeRabbit CLI (a reviewer of
`scripts/review.ps1`, `docs/REVIEW_GATE.md`) is installed and signed in by the owner on the owner's
machine, from CodeRabbit's official installer (https://docs.coderabbit.ai/cli); it is not in
`pyproject.toml` or any `package.json`, CI never runs it, and the review falls back to the
next reviewer when it is missing. It sends the branch's diff to CodeRabbit's service, like
the other AI reviewers.

## Comparing candidates (before the recommendation)
Every comparison of dependencies (which package to use, whether to replace one) includes an
audit and advisory check of **each** candidate before a recommendation is made (owner
decision 2026-12-14), for the exact version that would be pinned:
- `web/`: `pnpm audit` reads the lockfile, so a candidate that is not installed is not
  covered by it. In a scratch copy of `web/` (never the working tree): `pnpm add
  <pkg>@<version> --lockfile-only`, then `pnpm audit`; and the package's GitHub advisories.
- Python: `pip-audit` on a requirements file naming the candidate and version; and its
  advisories.

The commands and a one-line result for each candidate are recorded in the repository's
trail: the PR body (`## New dependency`) when a PR adds the package, otherwise the
`docs/DECISIONS.md` row of the choice. A message in the conversation is an extra, not the
record; a recommendation without the record is not complete.

## The checklist (copy into the PR body under `## New dependency`)
For each package, on the `- Package(s):` line (the check reads only that line): name,
version, `pip` or `npm` (the registry; `web/` installs with pnpm), and why it is needed. Then:

1. **Maintained**: a release in the last 12 months; more than one maintainer, or an
   organization behind it. Open issues are answered.
2. **License**: MIT, BSD, Apache-2.0, ISC, MPL-2.0 or PSF-2.0 (the Python licence; owner,
   2026-12-14). No GPL/AGPL/SSPL, no unknown license.
   Ask the owner for anything else.
3. **No known vulnerability**: `pip-audit` / `pnpm audit` clean for the version; GitHub
   advisories checked (`mcp__github__check_dependency_vulnerabilities` or the advisory page).
4. **The real package**: the exact name checked against typosquats (`reqeusts`,
   `python-dotenv` vs `dotenv`), the publisher verified on PyPI/npm, reasonable download count.
5. **No surprise at install or run time**: no `postinstall` scripts doing more than building;
   telemetry off by default or disabled and documented (as for `@uipath/robot`).
6. **Pinned or bounded**: a lower and upper bound in `pyproject.toml` when the API matters
   (see `fastapi`), the lockfile `web/pnpm-lock.yaml` committed (`pnpm add <name>` in
   `web/`); web packages resolve to `https://registry.npmjs.org/` with a `sha512` integrity,
   and a package with an install script needs an `allowBuilds` entry with the reason.
7. **Needed**: no existing dependency or the standard library already does it. Prefer a small
   focused package to a framework.

Docs for the package come from Context7 (skill `mcp-workflow`).

## Enforcement
- `.github/workflows/dependency-vetting.yml` runs `scripts/dependency_gate.py` (the base
  branch's copy) on every PR, also when the body is edited: a new direct dependency that is
  not named in `## New dependency`, or an unticked box there, fails the check.
- Reviewers block a PR that adds a dependency without the section (`docs/REVIEW_CHECKLIST.md`).
- Dependabot PRs only bump versions; a Dependabot PR that adds a package fails the check and
  the owner vets it by hand.
