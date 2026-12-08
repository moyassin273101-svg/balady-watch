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
TRIVY = {"Results": [{"Target": "requirements.txt", "Vulnerabilities": [
    {"VulnerabilityID": "CVE-1", "PkgName": "lib", "InstalledVersion": "1.0",
     "FixedVersion": "1.1", "Severity": "MEDIUM"}]}]}
NPM = {"vulnerabilities": {"uuid": {"severity": "critical", "via": [{"title": "overflow"}]}}}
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


def test_npm_critical_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, text = _run(tmp_path, monkeypatch, "npm", NPM, "--gate")
    assert code == 1 and "CRITICAL" in text and "overflow" in text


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
    failed = {"results": {"failed_checks": [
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
    report = tmp_path / "npm.json"
    report.write_bytes(b"\xef\xbb\xbf" + json.dumps(NPM).encode())
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    assert security_report.main(["npm", str(report), "--gate"]) == 1      # read, and it blocks
