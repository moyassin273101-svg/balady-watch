<#
.SYNOPSIS
  Prove that a backup restores (docs/RECOVERY.md), or with -Target live put it back.

.DESCRIPTION
  Default (-Target check): verifies the backup against its SHA-256 manifest, restores each
  database into a THROWAWAY database (<name>_restore_check), compares every table's row
  count and the Alembic revision with the manifest, reads the object archive, runs a short
  API smoke against the restored app database, then drops the throwaway databases. The live
  data is not touched and nothing is stopped.

  -Target live replaces the live databases and uploads the objects. It runs every check
  first, is refused when APP_ENV=production or without a terminal, and asks you to type a
  confirmation phrase. Stop the API, the worker and Keycloak first (docs/RECOVERY.md).

.EXAMPLE
  powershell -File scripts/restore.ps1                       # check the newest backup
  powershell -File scripts/restore.ps1 -From C:\Users\me\BaladyWatchBackups\bw-20261213T092440Z
  powershell -File scripts/restore.ps1 -Target live
#>
param(
    [string]$From = "",
    [ValidateSet("check", "live")]
    [string]$Target = "check",
    [switch]$Keep,          # keep the *_restore_check databases to look at them
    [switch]$SkipSmoke,
    [switch]$AllowUnencrypted   # tests only
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$venvPy = Join-Path $root ".venv/Scripts/python.exe"
$py = if (Test-Path $venvPy) { $venvPy } else { "python" }
$flags = @("--target", $Target)
if ($From) { $flags += @("--from", $From) }
if ($Keep) { $flags += "--keep" }
if ($SkipSmoke) { $flags += "--skip-smoke" }
if ($AllowUnencrypted) { $flags += "--allow-unencrypted" }
& $py (Join-Path $root "scripts/restore_run.py") @flags
exit $LASTEXITCODE
