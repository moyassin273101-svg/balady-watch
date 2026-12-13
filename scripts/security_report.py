"""Turn a security tool's JSON report into a Markdown summary and a pass/fail verdict
(docs/SECURITY.md). Used by .github/workflows/security.yml and scripts/security.ps1, so CI and
the local run judge the same way.

    python scripts/security_report.py semgrep  semgrep.json  --gate
    python scripts/security_report.py bandit   bandit.json   --gate --only-paths changed.txt
    python scripts/security_report.py trivy    trivy.json    --gate
    python scripts/security_report.py npm      npm.json      --gate
    python scripts/security_report.py pnpm     pnpm.json     --gate
    python scripts/security_report.py pip-audit pip-audit.json
    python scripts/security_report.py checkov  checkov.json

The summary goes to stdout and, when set (CI), also to $GITHUB_STEP_SUMMARY. With --gate the exit
code is 1 when a finding blocks: High or Critical (semgrep: ERROR; bandit: Medium+ severity
with Medium+ confidence, like the hook's -ll -ii). --only-paths limits blocking to the files
listed (one per line: the files a change touches); the rest is still reported. pip-audit and
checkov carry no severity offline, so they only report. A missing or unreadable report, or one
that says the tool itself failed, exits 2: a tool that did not run is not a pass. Standard
library only."""
import argparse
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

BLOCKING = {"ERROR", "HIGH", "CRITICAL"}
RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}
MAX_ROWS = 50


class Finding(NamedTuple):
    severity: str
    location: str           # file:line, or the package
    rule: str
    message: str
    blocking: bool          # by the tool's own threshold (before --only-paths)
    path: str = ""          # the file, for --only-paths


class ToolFailed(ValueError):
    """The report says the tool did not complete its scan."""


def _semgrep(data: dict) -> list[Finding]:
    failures = [e for e in data.get("errors", []) if e.get("level") == "error"]
    if failures:
        raise ToolFailed(f"semgrep errors: {failures[0].get('message', failures[0])}"[:300])
    return [Finding(sev, f"{r['path']}:{r['start']['line']}", r["check_id"].rsplit(".", 1)[-1],
                    r["extra"].get("message", ""), sev in BLOCKING, r["path"])
            for r in data["results"]
            for sev in [r["extra"].get("severity", "INFO").upper()]]


def _bandit(data: dict) -> list[Finding]:
    if data.get("errors"):
        raise ToolFailed(f"bandit errors: {data['errors'][0]}"[:300])
    found: list[Finding] = []
    for r in data["results"]:
        sev, conf = r["issue_severity"].upper(), r["issue_confidence"].upper()
        path = r["filename"].replace("\\", "/").removeprefix("./")
        found.append(Finding(f"{sev} ({conf} confidence)", f"{path}:{r['line_number']}",
                             r["test_id"], r["issue_text"],
                             RANK.get(sev, 0) >= 2 and RANK.get(conf, 0) >= 2, path))
    return found


def _trivy(data: dict) -> list[Finding]:
    if "SchemaVersion" not in data:
        raise ToolFailed("not a trivy report")
    found: list[Finding] = []
    for result in data.get("Results") or []:
        target = result.get("Target", "")
        for v in result.get("Vulnerabilities") or []:
            sev, fixed = v.get("Severity", "UNKNOWN"), v.get("FixedVersion") or "no fix"
            found.append(Finding(sev, target, v.get("VulnerabilityID", ""),
                                 f"{v.get('PkgName')} {v.get('InstalledVersion')} (fixed: {fixed})",
                                 sev in BLOCKING, target))
        for m in result.get("Misconfigurations") or []:
            sev = m.get("Severity", "UNKNOWN")
            found.append(Finding(sev, target, m.get("ID", ""), m.get("Title", ""),
                                 sev in BLOCKING, target))
    return found


def _npm(data: dict) -> list[Finding]:
    if "error" in data or "vulnerabilities" not in data:
        raise ToolFailed(f"npm audit did not run: {data.get('error', data)}"[:300])
    found: list[Finding] = []
    for name, v in data["vulnerabilities"].items():
        titles = [x["title"] for x in v.get("via", []) if isinstance(x, dict) and "title" in x]
        sev = v.get("severity", "info").upper()
        found.append(Finding(sev, f"web/{name}", name, "; ".join(titles)
                             or "via " + ", ".join(map(str, v.get("via", []))),
                             sev in BLOCKING, "web/package-lock.json"))
    return found


def _pnpm(data: dict) -> list[Finding]:
    """`pnpm audit --json`: {"advisories": {id: {...}}, "metadata": {...}}."""
    if "error" in data or not isinstance(data.get("advisories"), dict):
        raise ToolFailed(f"pnpm audit did not run: {data.get('error', data)}"[:300])
    found: list[Finding] = []
    for a in data["advisories"].values():
        sev = str(a.get("severity", "info")).upper()
        versions = sorted({str(f.get("version", "")) for f in a.get("findings", [])} - {""})
        found.append(Finding(
            sev, f"web/{a.get('module_name', '?')} {', '.join(versions)}".rstrip(),
            str(a.get("github_advisory_id") or a.get("id", "")),
            f"{a.get('title', '')} (fixed: {a.get('patched_versions') or 'no fix'})",
            sev in BLOCKING, "web/pnpm-lock.yaml"))
    return found


def _pip_audit(data: dict) -> list[Finding]:
    return [Finding("UNRATED", f"{d['name']} {d['version']}", v["id"],
                    "fix: " + (", ".join(v.get("fix_versions") or []) or "none"), False)
            for d in data["dependencies"] for v in d.get("vulns", [])]


def _checkov(data: list) -> list[Finding]:
    reports = [r for doc in data for r in (doc if isinstance(doc, list) else [doc])]
    if any("check_type" not in r and "passed" not in r for r in reports):
        raise ToolFailed("not a checkov report")
    return [Finding((c.get("severity") or "UNRATED").upper(),
                    f"{c.get('file_path', '')}:{(c.get('file_line_range') or [0])[0]}",
                    c.get("check_id", ""), c.get("check_name", ""), False)
            for report in reports for c in (report.get("results") or {}).get("failed_checks", [])]


def load(path: Path) -> list:
    """Every JSON document in the file: checkov writes one per framework, back to back."""
    text = path.read_text(encoding="utf-8-sig").strip()     # PowerShell 5.1 writes a BOM
    decoder, docs, at = json.JSONDecoder(), [], 0
    while at < len(text):
        doc, at = decoder.raw_decode(text, at)
        docs.append(doc)
        while at < len(text) and text[at].isspace():             # to the next document
            at += 1
    if not docs:
        raise ValueError("empty report")
    return docs


PARSERS: dict[str, Callable[..., list[Finding]]] = {
    "semgrep": _semgrep, "bandit": _bandit, "trivy": _trivy, "npm": _npm,
    "pnpm": _pnpm,
    "pip-audit": _pip_audit, "checkov": _checkov,
}


def render(title: str, findings: list[Finding], blocking: list[Finding], gate: bool) -> str:
    verdict = (f"**{len(blocking)} blocking**" if blocking
               else "no blocking finding" if gate else "report only")
    lines = [f"### {title}", "", f"{len(findings)} finding(s), {verdict}.", ""]
    if findings:
        ordered = sorted(findings, key=lambda f: (f not in blocking, not f.blocking,
                                                  f.severity, f.location))
        lines += ["| Severity | Location | Rule | Detail |", "|---|---|---|---|"]
        lines += [f"| {'**' + f.severity + '**' if f in blocking else f.severity} "
                  f"| `{f.location}` | {f.rule} | {f.message.replace('|', '/')[:160]} |"
                  for f in ordered[:MAX_ROWS]]
        if len(findings) > MAX_ROWS:
            lines.append(f"\n… and {len(findings) - MAX_ROWS} more (see the job's artifact).")
    return "\n".join(lines) + "\n\n"


def write(text: str) -> None:
    """To stdout (the job log, the local run) and, in CI, also to the job summary: the log
    is what the API and `gh run view --log` can read."""
    sys.stdout.write(text)
    target = os.getenv("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as out:
            out.write(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tool", choices=sorted(PARSERS))
    parser.add_argument("report", type=Path)
    parser.add_argument("--gate", action="store_true", help="exit 1 when a finding blocks")
    parser.add_argument("--only-paths", type=Path, default=None,
                        help="block only on findings in these files (one path per line)")
    parser.add_argument("--title", default=None)
    args = parser.parse_args(argv)
    title = args.title or args.tool
    try:
        docs = load(args.report)
        findings = PARSERS[args.tool](docs if args.tool == "checkov" else docs[0])
        scope = (None if args.only_paths is None else
                 {line.strip().replace("\\", "/") for line in
                  args.only_paths.read_text(encoding="utf-8-sig").splitlines() if line.strip()})
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        write(f"### {title}\n\n**The report could not be read or the tool failed ({error}): "
              f"failing.**\n\n")
        return 2
    blocking = [f for f in findings if f.blocking and (scope is None or f.path in scope)]
    blocking = blocking if args.gate else []
    write(render(title, findings, blocking, args.gate))
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
