<#
.SYNOPSIS
  One-time setup for a clone of Balady Watch: enable the repo's git hooks (review gate).

.DESCRIPTION
  core.hooksPath=.githooks enables:
    pre-commit  gitleaks + ruff + eslint (web/), via .pre-commit-config.yaml
    pre-push    blocks pushes to main and any code commit without an independent review
                committed in reviews/<branch>.md (scripts/review_gate.py)
  Needs the dev dependencies in .venv (pip install -e ".[dev]"). Never use --no-verify.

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

$preCommit = Join-Path $root ".venv/Scripts/pre-commit.exe"
if (-not (Test-Path $preCommit)) {
    Write-Error "pre-commit is not installed in .venv: run  pip install -e `".[dev]`"  and re-run this script."
}
# Download/build the hook environments now rather than on the first commit.
& $preCommit install-hooks
if ($LASTEXITCODE -ne 0) { Write-Error "pre-commit install-hooks failed." }

Write-Host "Git hooks enabled (core.hooksPath=.githooks): pre-commit checks and the pre-push review gate."
Write-Host "Reviewer CLIs: opencode (signed in to OpenCode Zen), claude; GEMINI_API_KEY in .env for the Gemini fallback."
