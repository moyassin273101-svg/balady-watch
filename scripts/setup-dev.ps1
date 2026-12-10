<#
.SYNOPSIS
  One-time setup for a clone of Balady Watch: enable the repo's git hooks (review gate).

.DESCRIPTION
  core.hooksPath=.githooks enables:
    pre-commit  gitleaks + ruff + eslint (web/), via .pre-commit-config.yaml
    pre-push    blocks pushes to main and any code commit without an independent review
                committed in reviews/<branch>.md (scripts/review_gate.py)
  Needs the dev dependencies in .venv (pip install -e ".[dev]"). Never use --no-verify.
  Also creates .playwright-mcp/secrets.env (git-ignored) when it is missing, through
  scripts/playwright_secrets.ps1: the Playwright MCP server does not start without it
  (docs/MCP.md "Secrets"). It holds KC_DEMO_PASSWORD from .env only (empty, with a warning,
  when .env has none); the value is never printed. Delete it and re-run to refresh it.

.EXAMPLE
  powershell -File scripts/setup-dev.ps1
#>
$ErrorActionPreference = "Stop"

$root = (git rev-parse --show-toplevel).Trim()
Set-Location $root

git config core.hooksPath .githooks
$configured = (git config core.hooksPath).Trim()
if ($configured -ne ".githooks") {
    Write-Error "core.hooksPath is '$configured', expected '.githooks'."
}

# Playwright MCP --secrets file: KC_DEMO_PASSWORD only, never printed (docs/MCP.md "Secrets").
# Checked before the file is written: a secret never lands in a path git would commit.
git check-ignore -q --no-index (Join-Path $root ".playwright-mcp/secrets.env")
if ($LASTEXITCODE -ne 0) { Write-Error ".playwright-mcp/ is not git-ignored: secrets file not written." }
& (Join-Path $PSScriptRoot "playwright_secrets.ps1") -Root $root

$preCommit = Join-Path $root ".venv/Scripts/pre-commit.exe"
if (-not (Test-Path $preCommit)) {
    Write-Error "pre-commit is not installed in .venv: run  pip install -e `".[dev]`"  and re-run this script."
}
# Download/build the hook environments now rather than on the first commit.
& $preCommit install-hooks
if ($LASTEXITCODE -ne 0) { Write-Error "pre-commit install-hooks failed." }

Write-Host "Git hooks enabled (core.hooksPath=.githooks): pre-commit checks and the pre-push review gate."
Write-Host "Reviewer CLIs: opencode (signed in to OpenCode Zen), claude; GEMINI_API_KEY in .env for the Gemini fallback."
