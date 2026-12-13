"""scripts/security_report.py: High/Critical blocks with --gate, the rest is reported, and a
missing report is a failure, never a pass."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import security_report  # noqa: E402

SEMGREP = {"results": [
    {"check_id": "python.lang.security.x.avoid-eval", "path": "app/a.py", "start": {"line": 3},
     "extra": {"severity": "ERROR", "message": "eval | of input"}},
    {"check_id": "yaml.github-actions.mutable-tag", "path": "ci.yml", "start": {"line": 9},
     "extra": {"severity": "WARNING", "message": "pin it"}}]}
TRIVY = {"SchemaVersion": 2, "Results": [{"Target": "requirements.txt", "Vulnerabilities": [
    {"VulnerabilityID": "CVE-1", "PkgName": "lib", "InstalledVersion": "1.0",
     "FixedVersion": "1.1", "Severity": "MEDIUM"}]}]}
PNPM = {"advisories": {"1119441": {
    "findings": [{"version": "8.3.2", "paths": [".>@uipath/robot>uuid"]}], "id": 1119441,
    "title": "uuid: missing bounds check", "module_name": "uuid", "severity": "moderate",
    "patched_versions": ">=11.1.1", "github_advisory_id": "GHSA-w5hq-g745-h8pq"}},
    "metadata": {"vulnerabilities": {"moderate": 1}}}
PIP_AUDIT = {"dependencies": [{"name": "lib", "version": "1.0",
                               "vulns": [{"id": "GHSA-1", "fix_versions": ["1.1"]}]}]}


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tool: str, data: object,
         *flags: str) -> tuple[int, str]:
    report, summary = tmp_path / "report.json", tmp_path / "summary.md"
    report.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    code = security_report.main([tool, str(report), *flags])
    return code, summary.read_text(encoding="utf-8")


def test_a_blocking_semgrep_finding_fails_the_gate(tmp_path: Path,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    code, text = _run(tmp_path, monkeypatch, "semgrep", SEMGREP, "--gate")
    assert code == 1
    assert "1 blocking" in text and "`app/a.py:3`" in text and "avoid-eval" in text
    assert "eval / of input" in text                    # a pipe cannot break the table
    assert text.index("ERROR") < text.index("WARNING")  # blocking first


def test_without_gate_it_only_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, text = _run(tmp_path, monkeypatch, "semgrep", SEMGREP)
    assert code == 0 and "report only" in text


def test_medium_does_not_block(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, text = _run(tmp_path, monkeypatch, "trivy", TRIVY, "--gate")
    assert code == 0 and "CVE-1" in text and "fixed: 1.1" in text


def test_the_npm_audit_format_is_no_longer_read(tmp_path: Path,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """web/ uses pnpm: there is no npm parser, and an `npm audit` report handed to the pnpm
    parser is "did not run" (exit 2), never a pass."""
    npm_report = {"vulnerabilities": {"uuid": {"severity": "critical", "via": []}}}
    assert "npm" not in security_report.PARSERS
    with pytest.raises(SystemExit):
        _run(tmp_path, monkeypatch, "npm", npm_report, "--gate")
    code, text = _run(tmp_path, monkeypatch, "pnpm", npm_report, "--gate")
    assert code == 2 and "did not run" in text


def test_pnpm_moderate_is_reported_and_does_not_block(tmp_path: Path,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    code, text = _run(tmp_path, monkeypatch, "pnpm", PNPM, "--gate")
    assert code == 0 and "MODERATE" in text and "GHSA-w5hq-g745-h8pq" in text
    assert "web/uuid 8.3.2" in text and "fixed: >=11.1.1" in text


@pytest.mark.parametrize("severity", ["high", "critical"])
def test_pnpm_high_and_critical_block(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                      severity: str) -> None:
    advisory = {**PNPM["advisories"]["1119441"], "severity": severity, "patched_versions": None}
    code, text = _run(tmp_path, monkeypatch, "pnpm", {"advisories": {"1": advisory}}, "--gate")
    assert code == 1 and "1 blocking" in text and "no fix" in text


def test_pnpm_without_advisories_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, text = _run(tmp_path, monkeypatch, "pnpm", {"advisories": {}, "metadata": {}}, "--gate")
    assert code == 0 and "no blocking finding" in text


def test_pip_audit_has_no_severity_and_never_blocks(tmp_path: Path,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    code, text = _run(tmp_path, monkeypatch, "pip-audit", PIP_AUDIT, "--gate")
    assert code == 0 and "GHSA-1" in text and "UNRATED" in text


def test_a_missing_report_is_a_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert security_report.main(["trivy", str(tmp_path / "none.json"), "--gate"]) == 2
    assert "could not be read" in summary.read_text(encoding="utf-8")


def test_checkov_accepts_one_report_or_a_list(tmp_path: Path,
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    failed = {"check_type": "github_actions", "results": {"failed_checks": [
        {"check_id": "CKV_GHA_7", "check_name": "inputs", "file_path": "/w.yml",
         "file_line_range": [4, 9], "severity": None}]}}
    for data in (failed, [failed]):
        code, text = _run(tmp_path, monkeypatch, "checkov", data, "--gate")
        assert code == 0 and "CKV_GHA_7" in text and "`/w.yml:4`" in text


def test_checkov_writes_documents_back_to_back(tmp_path: Path,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """One summary per framework, concatenated; an empty summary is no finding."""
    report, summary = tmp_path / "checkov.json", tmp_path / "summary.md"
    empty = {"passed": 0, "failed": 0, "resource_count": 0}
    doc = json.dumps(empty, indent=4)
    report.write_text(f"{doc}\n{doc}\n", encoding="utf-8")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert security_report.main(["checkov", str(report)]) == 0
    assert "0 finding(s)" in summary.read_text(encoding="utf-8")


def test_an_empty_report_is_a_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    (tmp_path / "blank.json").write_text("  \n", encoding="utf-8")
    assert security_report.main(["trivy", str(tmp_path / "blank.json"), "--gate"]) == 2
    assert "empty report" in summary.read_text(encoding="utf-8")


def test_a_bom_from_windows_powershell_is_read(tmp_path: Path,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    report = tmp_path / "pnpm.json"
    critical = {"advisories": {"1": {**PNPM["advisories"]["1119441"], "severity": "critical"}}}
    report.write_bytes(b"\xef\xbb\xbf" + json.dumps(critical).encode())
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    assert security_report.main(["pnpm", str(report), "--gate"]) == 1      # read, and it blocks


BANDIT = {"errors": [], "results": [
    {"filename": "./app/services/email_render.py", "line_number": 42, "test_id": "B701",
     "issue_severity": "HIGH", "issue_confidence": "HIGH", "issue_text": "autoescape"},
    {"filename": "app/extractor.py", "line_number": 220, "test_id": "B110",
     "issue_severity": "LOW", "issue_confidence": "HIGH", "issue_text": "try/except/pass"},
    {"filename": "api/deps.py", "line_number": 25, "test_id": "B105",
     "issue_severity": "MEDIUM", "issue_confidence": "LOW", "issue_text": "password?"}]}


def test_bandit_blocks_like_the_hook(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """-ll -ii: Medium+ severity AND Medium+ confidence; Low, or Low confidence, is printed."""
    code, text = _run(tmp_path, monkeypatch, "bandit", BANDIT, "--gate")
    assert code == 1 and "1 blocking" in text
    assert "`app/services/email_render.py:42`" in text and "B110" in text and "B105" in text


def test_only_paths_limits_what_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    changed = tmp_path / "changed.txt"
    changed.write_text("app/extractor.py\napi/deps.py\n", encoding="utf-8")
    code, text = _run(tmp_path, monkeypatch, "bandit", BANDIT, "--gate",
                      "--only-paths", str(changed))
    assert code == 0 and "B701" in text                 # reported, not blocking: not changed
    changed.write_text("app\\services\\email_render.py\n", encoding="utf-8")  # Windows path
    code, _ = _run(tmp_path, monkeypatch, "bandit", BANDIT, "--gate", "--only-paths", str(changed))
    assert code == 1


@pytest.mark.parametrize(("tool", "data"), [
    ("pnpm", {"error": {"code": "ERR_PNPM_AUDIT_BAD_RESPONSE", "message": "registry 503"}}),
    ("pnpm", {"vulnerabilities": {}}),
    ("semgrep", {"results": [], "errors": [{"level": "error", "message": "rule failed"}]}),
    ("bandit", {"results": [], "errors": [{"filename": "x.py", "reason": "syntax error"}]}),
    ("trivy", {"error": "db download failed"}),
    ("pip-audit", {"error": "resolution failed"}),
    ("checkov", {"message": "unexpected"}),
])
def test_a_tool_that_failed_is_not_a_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                          tool: str, data: dict) -> None:
    code, text = _run(tmp_path, monkeypatch, tool, data, "--gate")
    assert code == 2 and "failing" in text


def test_a_semgrep_warning_level_error_is_not_a_failure(tmp_path: Path,
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """A file semgrep could not parse (level warn) does not void the whole scan."""
    data = {"results": [], "errors": [{"level": "warn", "message": "partial parse"}]}
    code, _ = _run(tmp_path, monkeypatch, "semgrep", data, "--gate")
    assert code == 0


@pytest.mark.parametrize("severity", ["HIGH", "CRITICAL"])
def test_a_high_or_critical_dependency_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                              severity: str) -> None:
    data = {"SchemaVersion": 2, "Results": [{"Target": "web/package-lock.json",
                                             "Vulnerabilities": [
        {"VulnerabilityID": "CVE-2", "PkgName": "next", "InstalledVersion": "16.0.0",
         "FixedVersion": "16.0.1", "Severity": severity}]}]}
    code, text = _run(tmp_path, monkeypatch, "trivy", data, "--gate")
    assert code == 1 and "1 blocking" in text and "CVE-2" in text


def test_a_high_misconfiguration_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = {"SchemaVersion": 2, "Results": [{"Target": "infra/Dockerfile", "Misconfigurations": [
        {"ID": "DS-0002", "Title": "Image user should not be root", "Severity": "HIGH"},
        {"ID": "DS-0026", "Title": "No HEALTHCHECK", "Severity": "LOW"}]}]}
    code, text = _run(tmp_path, monkeypatch, "trivy", data, "--gate")
    assert code == 1 and "1 blocking" in text and "DS-0002" in text and "DS-0026" in text


def test_the_summary_is_also_in_the_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    """The job log is what `gh run view --log` and the API can read; the summary is not."""
    code, summary = _run(tmp_path, monkeypatch, "trivy", TRIVY, "--gate")
    assert code == 0 and "CVE-1" in capsys.readouterr().out and "CVE-1" in summary
