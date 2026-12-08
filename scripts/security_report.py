"""Turn a security tool's JSON report into a Markdown summary and a pass/fail verdict
(docs/SECURITY.md). Used by .github/workflows/security.yml and scripts/security.ps1, so CI and
the local run judge the same way.

    python scripts/security_report.py semgrep  semgrep.json  --gate
    python scripts/security_report.py trivy    trivy.json    --gate
    python scripts/security_report.py npm      npm.json      --gate
    python scripts/security_report.py pip-audit pip-audit.json
    python scripts/security_report.py checkov  checkov.json

The summary goes to $GITHUB_STEP_SUMMARY when set (CI), else to stdout. With --gate the exit
code is 1 when a finding is High or Critical (semgrep: ERROR). pip-audit and checkov carry no
severity offline, so they only report. A missing or unreadable report fails (exit 2): a tool
that did not run is not a pass. Standard library only."""
import argparse
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path

# (severity, location, rule, message)
Finding = tuple[str, str, str, str]
BLOCKING = {"ERROR", "HIGH", "CRITICAL"}
MAX_ROWS = 50


def _semgrep(data: dict) -> list[Finding]:
    return [(r["extra"].get("severity", "INFO").upper(), f"{r['path']}:{r['start']['line']}",
             r["check_id"].rsplit(".", 1)[-1], r["extra"].get("message", ""))
            for r in data.get("results", [])]


def _trivy(data: dict) -> list[Finding]:
    found: list[Finding] = []
    for result in data.get("Results") or []:
        target = result.get("Target", "")
        for v in result.get("Vulnerabilities") or []:
            fixed = v.get("FixedVersion") or "no fix"
            found.append((v.get("Severity", "UNKNOWN"), target, v.get("VulnerabilityID", ""),
                          f"{v.get('PkgName')} {v.get('InstalledVersion')} (fixed: {fixed})"))
        for m in result.get("Misconfigurations") or []:
            found.append((m.get("Severity", "UNKNOWN"), target, m.get("ID", ""),
                          m.get("Title", "")))
    return found


def _npm(data: dict) -> list[Finding]:
    found: list[Finding] = []
    for name, v in (data.get("vulnerabilities") or {}).items():
        titles = [x["title"] for x in v.get("via", []) if isinstance(x, dict) and "title" in x]
        found.append((v.get("severity", "info").upper(), f"web/{name}", name,
                      "; ".join(titles) or "via " + ", ".join(map(str, v.get("via", [])))))
    return found


def _pip_audit(data: dict) -> list[Finding]:
    return [("UNRATED", f"{d['name']} {d['version']}", v["id"],
             "fix: " + (", ".join(v.get("fix_versions") or []) or "none"))
            for d in data.get("dependencies", []) for v in d.get("vulns", [])]


def _checkov(data: list) -> list[Finding]:
    reports = [r for doc in data for r in (doc if isinstance(doc, list) else [doc])]
    return [((c.get("severity") or "UNRATED").upper(),
             f"{c.get('file_path', '')}:{(c.get('file_line_range') or [0])[0]}",
             c.get("check_id", ""), c.get("check_name", ""))
            for report in reports for c in (report.get("results") or {}).get("failed_checks", [])]


def load(path: Path) -> list:
    """Every JSON document in the file: checkov writes one per framework, back to back."""
    text = path.read_text(encoding="utf-8-sig").strip()     # PowerShell 5.1 writes a BOM
    decoder, docs, at = json.JSONDecoder(), [], 0
    while at < len(text):
        doc, end = decoder.raw_decode(text, at)
        docs.append(doc)
        at = end + len(text[end:]) - len(text[end:].lstrip())    # skip the whitespace between
    if not docs:
        raise ValueError("empty report")
    return docs


PARSERS: dict[str, Callable[..., list[Finding]]] = {
    "semgrep": _semgrep, "trivy": _trivy, "npm": _npm, "pip-audit": _pip_audit,
    "checkov": _checkov,
}


def render(tool: str, title: str, findings: list[Finding], gate: bool) -> str:
    blocking = [f for f in findings if f[0] in BLOCKING] if gate else []
    verdict = (f"**{len(blocking)} blocking (High/Critical)**" if blocking
               else "no blocking finding" if gate else "report only")
    lines = [f"### {title}", "", f"{len(findings)} finding(s), {verdict}.", ""]
    if findings:
        ordered = sorted(findings, key=lambda f: (f[0] not in BLOCKING, f[0], f[1]))
        lines += ["| Severity | Location | Rule | Detail |", "|---|---|---|---|"]
        lines += [f"| {s} | `{loc}` | {rule} | {msg.replace('|', '/')[:160]} |"
                  for s, loc, rule, msg in ordered[:MAX_ROWS]]
        if len(findings) > MAX_ROWS:
            lines.append(f"\n… and {len(findings) - MAX_ROWS} more (see the job's artifact).")
    return "\n".join(lines) + "\n\n"


def write(text: str) -> None:
    target = os.getenv("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as out:
            out.write(text)
    else:
        sys.stdout.write(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tool", choices=sorted(PARSERS))
    parser.add_argument("report", type=Path)
    parser.add_argument("--gate", action="store_true", help="exit 1 on High/Critical")
    parser.add_argument("--title", default=None)
    args = parser.parse_args(argv)
    title = args.title or args.tool
    try:
        docs = load(args.report)
        findings = PARSERS[args.tool](docs if args.tool == "checkov" else docs[0])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        write(f"### {title}\n\n**The report could not be read ({error}): failing.**\n\n")
        return 2
    write(render(args.tool, title, findings, args.gate))
    return 1 if args.gate and any(f[0] in BLOCKING for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
