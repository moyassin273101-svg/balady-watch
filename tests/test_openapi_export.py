"""Tests for the OpenAPI contract export (api/openapi_export.py and the CLI command)."""
import json
from pathlib import Path

from typer.testing import CliRunner

import cli
from api.openapi_export import export_openapi, is_up_to_date, render_openapi


def test_render_is_stable_and_contains_paths() -> None:
    first = render_openapi()
    assert first == render_openapi()
    schema = json.loads(first)
    assert "/api/v1/licenses" in schema["paths"]
    assert first.endswith("\n")


def test_export_writes_then_reports_unchanged(tmp_path: Path) -> None:
    target = tmp_path / "openapi.json"
    assert not is_up_to_date(target)
    assert export_openapi(target) is True
    assert is_up_to_date(target)
    assert export_openapi(target) is False


def test_cli_check_fails_when_stale_and_passes_after_export(tmp_path: Path) -> None:
    target = tmp_path / "openapi.json"
    target.write_text("{}\n", encoding="utf-8")
    runner = CliRunner()
    stale = runner.invoke(cli.cli, ["export-openapi", "--path", str(target), "--check"])
    assert stale.exit_code == 1
    assert target.read_text(encoding="utf-8") == "{}\n"

    assert runner.invoke(cli.cli, ["export-openapi", "--path", str(target)]).exit_code == 0
    fresh = runner.invoke(cli.cli, ["export-openapi", "--path", str(target), "--check"])
    assert fresh.exit_code == 0


def test_committed_contract_is_up_to_date() -> None:
    """openapi.json at the repo root must match the API (regenerate with export-openapi)."""
    assert is_up_to_date(Path(__file__).resolve().parents[1] / "openapi.json")
