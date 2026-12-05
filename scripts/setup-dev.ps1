<#
.SYNOPSIS
  One-time setup for a clone of Balady Watch: enable the repo's git hooks.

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
Write-Host "Git hooks enabled (core.hooksPath=.githooks): pushes to main are blocked."
