<#
.SYNOPSIS
  Start/stop the local infrastructure (infra/docker-compose.yml) with values from .env.

.DESCRIPTION
  up      Fill missing secrets in .env with random values, then start everything and wait
          until every service is healthy (one-shot init jobs must exit 0).
  down    Stop the containers (data volumes are kept).
  reset   Stop and DELETE the data volumes (Postgres, SeaweedFS). Asks for confirmation.
  status  Show services and health.
  logs    Follow logs (optionally of one service: -Service keycloak).
  smoke   Functional checks of every service (scripts/smoke_infra.py).
  backup  Back up the app database, the Keycloak database and the documents bucket to a
          folder outside the repository (scripts/backup.ps1, docs/RECOVERY.md). Runs online.
  mcp-role  Create or update the read-only Postgres role bw_mcp_readonly used by the
          Postgres MCP server (scripts/mcp_readonly_role.sql, docs/MCP.md). Generates
          MCP_DB_PASSWORD in .env if missing. Needs the stack running; changes nothing else.

  -Observability (with up): also start Langfuse (profile "observability", agent traces on
          http://localhost:3001) and generate its secrets and the agent's LANGFUSE_* keys.

.EXAMPLE
  powershell -File scripts/infra.ps1 up
  powershell -File scripts/infra.ps1 up -Observability
  powershell -File scripts/infra.ps1 logs -Service temporal
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet("up", "down", "reset", "status", "logs", "smoke", "mcp-role", "backup")]
    [string]$Command = "up",
    [string]$Service = "",
    [switch]$Observability
)
$ErrorActionPreference = "Stop"

$root = (git rev-parse --show-toplevel).Trim()
Set-Location $root
$envFile = Join-Path $root ".env"
$compose = @("compose", "-f", "infra/docker-compose.yml", "--env-file", ".env")
# down/reset/status/logs see the Langfuse services too; up starts them only when asked.
$withLangfuse = $compose + @("--profile", "observability")
$upCompose = if ($Observability) { $withLangfuse } else { $compose }

# Secrets that may be generated locally when missing or empty in .env.
$generated = @("POSTGRES_PASSWORD", "KEYCLOAK_DB_PASSWORD", "TEMPORAL_DB_PASSWORD",
               "KC_ADMIN_PASSWORD", "KC_DEMO_PASSWORD", "S3_ACCESS_KEY", "S3_SECRET_KEY",
               "MCP_DB_PASSWORD")
if ($Observability) {
    $generated += @("LANGFUSE_DB_PASSWORD", "LANGFUSE_SALT", "LANGFUSE_ENCRYPTION_KEY",
                    "LANGFUSE_NEXTAUTH_SECRET", "LANGFUSE_ADMIN_PASSWORD", "CLICKHOUSE_PASSWORD",
                    "REDIS_PASSWORD", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY",
                    "LANGFUSE_HOST")
}

function New-Secret {
    $bytes = New-Object byte[] 18
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    # URL/shell-safe: letters and digits only.
    return ([Convert]::ToBase64String($bytes) -replace "[^A-Za-z0-9]", "x")
}

function New-Value([string]$Name) {
    switch ($Name) {
        "LANGFUSE_ENCRYPTION_KEY" {        # 256 bits as 64 hex characters (Langfuse rule)
            $bytes = New-Object byte[] 32
            [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
            return (($bytes | ForEach-Object { $_.ToString("x2") }) -join "")
        }
        "LANGFUSE_PUBLIC_KEY" { return "pk-lf-$(New-Secret)" }
        "LANGFUSE_SECRET_KEY" { return "sk-lf-$(New-Secret)" }
        "LANGFUSE_HOST" { return "http://127.0.0.1:3001" }
        default { return New-Secret }
    }
}

function Initialize-EnvFile([string[]]$Names = $generated) {
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    if (-not (Test-Path $envFile)) {
        Copy-Item (Join-Path $root ".env.example") $envFile
    }
    $text = [IO.File]::ReadAllText($envFile, $utf8)
    $added = @()
    foreach ($name in $Names) {
        $m = [regex]::Match($text, "(?m)^$name=(.*)$")
        if ($m.Success -and $m.Groups[1].Value.Trim()) { continue }
        $line = "$name=$(New-Value $name)"
        if ($m.Success) {
            $text = $text.Remove($m.Index, $m.Length).Insert($m.Index, $line)
        } else {
            $text = $text.TrimEnd() + "`n$line`n"
        }
        $added += $name
    }
    # DB role passwords are set only when the Postgres volume is first created; a new value
    # would no longer match the existing volume and Keycloak/Temporal would fail to log in.
    $dbSecrets = @($added | Where-Object { $_ -in @("POSTGRES_PASSWORD", "KEYCLOAK_DB_PASSWORD", "TEMPORAL_DB_PASSWORD") })
    if ($dbSecrets.Count) {
        # `volume ls` writes nothing to stderr when the volume is missing (PS 5.1-safe).
        $volume = & docker volume ls -q --filter "name=^balady-watch_postgres-data$"
        if ($volume) {
            Write-Error ("$($dbSecrets -join ', ') missing from .env but the Postgres volume already " +
                "exists with the old passwords. Restore them in .env, or wipe the data: scripts/infra.ps1 reset")
        }
    }
    if ($added.Count) {
        [IO.File]::WriteAllText($envFile, $text, $utf8)
        Write-Host "Generated in .env: $($added -join ', ')"
    }
}

function Get-EnvValue([string]$Name, [string]$Default = "") {
    $m = [regex]::Match([IO.File]::ReadAllText($envFile), "(?m)^$Name=(.*)$")
    if ($m.Success -and $m.Groups[1].Value.Trim()) { return $m.Groups[1].Value.Trim() }
    return $Default
}

# One-shot init jobs: must exit 0. Every other service must be running and healthy
# (or running, if it has no healthcheck).
$oneShot = @("temporal-schema", "temporal-namespace", "seaweedfs-init", "langfuse-init",
             "langfuse-bucket")

function Wait-Healthy([int]$TimeoutSeconds) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        # Compose >= 2.21 prints one JSON object per line; older versions print one array.
        $rows = @(& docker @upCompose ps -a --format json | ForEach-Object { $_ | ConvertFrom-Json } |
            ForEach-Object { $_ })
        $pending = @()
        foreach ($r in $rows) {
            if ($oneShot -contains $r.Service) {
                if ($r.State -eq "exited" -and $r.ExitCode -ne 0) {
                    Write-Warning "$($r.Service) failed (exit $($r.ExitCode))."
                    return $false
                }
                if ($r.State -ne "exited") { $pending += $r.Service }
            } elseif ($r.State -ne "running" -or ($r.Health -and $r.Health -ne "healthy")) {
                $pending += $r.Service
            }
        }
        if ($rows -and -not $pending) { return $true }
        Write-Host ("waiting for: " + ($pending -join ", "))
        Start-Sleep -Seconds 5
    }
    return $false
}

switch ($Command) {
    "up" {
        Initialize-EnvFile
        # Not `up --wait`: Compose treats one-shot init jobs that exit 0 as failures.
        & docker @upCompose up -d
        if ($LASTEXITCODE -ne 0) { Write-Error "docker compose up failed." }
        if (-not (Wait-Healthy -TimeoutSeconds 420)) {
            & docker @upCompose ps -a
            Write-Error "Some services did not become healthy. See: scripts/infra.ps1 logs -Service <name>"
        }
        & docker @upCompose ps
        Write-Host ""
        Write-Host "Keycloak   http://localhost:8180  (realm deraah; users *@deraah.test / KC_DEMO_PASSWORD)"
        Write-Host "Temporal   127.0.0.1:7233, UI http://localhost:8088"
        Write-Host "S3         http://localhost:8333  (bucket from S3_BUCKET), filer UI http://localhost:8888"
        Write-Host "Mailpit    http://localhost:8025  (SMTP localhost:1025)"
        Write-Host "Postgres   localhost:5432"
        if ($Observability) {
            Write-Host "Langfuse   http://localhost:3001  (langfuse@deraah.test / LANGFUSE_ADMIN_PASSWORD; agent keys LANGFUSE_* in .env)"
        }
    }
    "down" { & docker @withLangfuse down }
    "reset" {
        $answer = Read-Host "Delete ALL local infra data (Postgres, SeaweedFS volumes)? Type 'yes'"
        if ($answer -ne "yes") { Write-Host "Cancelled."; return }
        & docker @withLangfuse down -v
    }
    "status" { & docker @withLangfuse ps -a }
    "smoke" {
        $venvPy = Join-Path $root ".venv/Scripts/python.exe"
        $py = if (Test-Path $venvPy) { $venvPy } else { "python" }
        & $py (Join-Path $root "scripts/smoke_infra.py")
        if ($LASTEXITCODE -ne 0) { Write-Error "Smoke checks failed." }
    }
    "backup" {
        & powershell -NoProfile -File (Join-Path $root "scripts/backup.ps1")
        if ($LASTEXITCODE -ne 0) { Write-Error "Backup failed (see the message above)." }
    }
    "mcp-role" {
        Initialize-EnvFile -Names @("MCP_DB_PASSWORD")
        $user = Get-EnvValue "POSTGRES_USER" "balady"
        $db = Get-EnvValue "POSTGRES_DB" "balady"
        # The password goes in over stdin as a psql variable, never on a command line; terse
        # errors without context so a failing statement is not echoed with it.
        $vars = "\set VERBOSITY terse`n\set SHOW_CONTEXT never`n" +
            "\set pw '$(Get-EnvValue "MCP_DB_PASSWORD")'`n\set db '$db'`n\set owner '$user'`n"
        $sql = [IO.File]::ReadAllText((Join-Path $root "scripts/mcp_readonly_role.sql"))
        ($vars + $sql) | & docker @compose exec -T postgres psql -q -X -U $user -d $db -f -
        if ($LASTEXITCODE -ne 0) { Write-Error "mcp-role failed (is the stack up? scripts/infra.ps1 status)." }
    }
    "logs" {
        if ($Service) { & docker @withLangfuse logs -f --tail 200 $Service }
        else { & docker @withLangfuse logs -f --tail 50 }
    }
}
