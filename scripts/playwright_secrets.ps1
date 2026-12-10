<#
.SYNOPSIS
  Create <Root>/.playwright-mcp/secrets.env for the Playwright MCP server (--secrets) if missing.

.DESCRIPTION
  The file holds KC_DEMO_PASSWORD from <Root>/.env and nothing else. .env is read as the app
  reads it (python-dotenv: one pair of surrounding quotes stripped; an unquoted " #" starts a
  comment); the value is written single-quoted (double-quoted if it holds a single quote), so
  Playwright's dotenv parser reads back exactly the same characters, # and spaces included. Without a
  value it is created empty, with a warning: the server does not start without the file
  (docs/MCP.md "Secrets"). An existing file is left alone. The value is never printed.
  Called by scripts/setup-dev.ps1; delete the file and re-run to refresh it.

.EXAMPLE
  powershell -File scripts/playwright_secrets.ps1 -Root .
#>
param([Parameter(Mandatory = $true)][string]$Root)
$ErrorActionPreference = "Stop"

$secrets = Join-Path $Root ".playwright-mcp/secrets.env"
if (Test-Path $secrets) {
    Write-Host ".playwright-mcp/secrets.env exists: left unchanged."
    exit 0
}
New-Item -ItemType Directory -Force (Split-Path $secrets) | Out-Null

$value = ""
$envFile = Join-Path $Root ".env"
if (Test-Path $envFile) {
    $m = Select-String -Path $envFile -Pattern '^\s*KC_DEMO_PASSWORD\s*=(.*)$' | Select-Object -First 1
    if ($m) {
        $value = $m.Matches[0].Groups[1].Value.Trim()
        if ($value.Length -ge 2 -and ($value[0] -eq '"' -or $value[0] -eq "'") -and
                $value[-1] -eq $value[0]) {
            $value = $value.Substring(1, $value.Length - 2)
        } else {
            $hash = $value.IndexOf(" #")
            if ($hash -ge 0) { $value = $value.Substring(0, $hash).TrimEnd() }
        }
    }
}

$line = ""
if ($value) {
    if (-not $value.Contains("'")) { $line = "KC_DEMO_PASSWORD='$value'`n" }
    elseif (-not $value.Contains('"')) { $line = "KC_DEMO_PASSWORD=`"$value`"`n" }
    else { Write-Warning "KC_DEMO_PASSWORD holds both quote characters: not copied." }
}
[IO.File]::WriteAllText($secrets, $line)      # UTF-8 without BOM
$value = $null; $line = $null; $m = $null
Write-Host "Created .playwright-mcp/secrets.env (git-ignored; restart Claude Code to load it)."
if ((Get-Item $secrets).Length -eq 0) {
    Write-Warning ("No KC_DEMO_PASSWORD in .env: .playwright-mcp/secrets.env is empty, so demo " +
                   "sign-in through Playwright will fail. Set it in .env, delete the file and re-run.")
}
