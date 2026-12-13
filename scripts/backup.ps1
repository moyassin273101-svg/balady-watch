<#
.SYNOPSIS
  Back up the local data: the app database, the Keycloak database and the documents bucket
  (docs/RECOVERY.md). Also: powershell -File scripts/infra.ps1 backup

.DESCRIPTION
  Runs online: nothing is stopped or restarted. pg_dump runs inside the Postgres container,
  so Windows needs no Postgres client. The backup goes to a new folder
  <BACKUP_DIR>\bw-<UTC timestamp> (default %USERPROFILE%\BaladyWatchBackups), never inside
  the repository, with a SHA-256 manifest and a log without secrets. Folders of this script
  older than BACKUP_RETENTION_DAYS (default 14) are deleted; the newest complete backup is
  always kept.

  A backup holds personal data and is encrypted with age (docs/RECOVERY.md "Encryption").
  Making a backup needs only the PUBLIC key (BACKUP_AGE_RECIPIENTS, or the recipients file
  that -NewKey creates under %USERPROFILE%\.balady-watch); the private key is needed only
  to restore, is kept off this machine and is never printed. If the private key file is
  found on this machine (the default folder or BACKUP_AGE_IDENTITY), the backup prints a
  WARNING and still succeeds (docs/RECOVERY.md "The private key").

  Exit code 0: a complete, verified backup. Anything else: it failed, the message says why,
  and no partial dump is left behind.

.EXAMPLE
  powershell -File scripts/backup.ps1
  powershell -File scripts/backup.ps1 -SkipS3
#>
param(
    [switch]$SkipS3,            # no object storage on this machine
    [switch]$AllowUnencrypted,  # tests only
    [switch]$NewKey             # create the age key pair, once (docs/RECOVERY.md)
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$venvPy = Join-Path $root ".venv/Scripts/python.exe"
$py = if (Test-Path $venvPy) { $venvPy } else { "python" }
$flags = @()
if ($SkipS3) { $flags += "--skip-s3" }
if ($AllowUnencrypted) { $flags += "--allow-unencrypted" }
if ($NewKey) { $flags = @("--new-key") }
& $py (Join-Path $root "scripts/backup_run.py") @flags
exit $LASTEXITCODE
