<#
.SYNOPSIS
  The Security workflow's checks on this machine (docs/SECURITY.md).

.DESCRIPTION
  Same tools, versions and verdicts as .github/workflows/security.yml:
    semgrep  whole repo (report) + what this branch adds over -Baseline (ERROR blocks)
    bandit   app/ api/ agents/ workflows/ through the pre-commit hooks (-ll -ii blocks)
    deps     pip-audit (report), npm audit (high blocks), trivy fs (HIGH/CRITICAL block)
    infra    trivy config (HIGH/CRITICAL block), checkov (report)
  Tools that are not Python run from official Docker images pinned by digest (nothing to install
  on Windows); pip-audit gets its own venv in .security\tools (never .venv). No code leaves the
  machine. Reports land in .security\ (git-ignored).

.EXAMPLE
  powershell -File scripts/security.ps1
  powershell -File scripts/security.ps1 -Only semgrep,deps -Baseline origin/main
#>
param(
    # Comma-separated (powershell -File passes "a,b" as one string): semgrep,bandit,deps,infra
    [string]$Only = "semgrep,bandit,deps,infra",
    [string]$Baseline = "origin/main"
)
$steps = @($Only -split "," | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$unknown = $steps | Where-Object { $_ -notin @("semgrep", "bandit", "deps", "infra") }
if ($unknown) { Write-Error "Unknown -Only value(s): $($unknown -join ', ')"; exit 2 }
# Continue, not Stop: Windows PowerShell 5.1 turns a native tool's stderr (pip-audit's
# warnings) into a terminating error. Native exit codes are checked where they matter.
$ErrorActionPreference = "Continue"

# Keep in step with .github/workflows/security.yml.
$SemgrepImage = "semgrep/semgrep:1.188.0@sha256:6b9720fe4840fd9469f9189ce61a8cfa5ff6200c786e7ef5a822c3ec58f880c8"
$TrivyImage = "aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36"
$CheckovImage = "bridgecrew/checkov:3.4.14@sha256:3f1d4443b31f76a125764803a786f1370a0fe84627d531e8890b7b5d35f73511"
$PipAuditVersion = "2.10.1"
$SemgrepRules = "--config p/python --config p/typescript --config p/owasp-top-ten " +
                "--config p/docker-compose --config p/github-actions"

$root = (git rev-parse --show-toplevel).Trim()
Set-Location $root
$out = Join-Path $root ".security"
New-Item -ItemType Directory -Force $out | Out-Null
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "No .venv: see CLAUDE.md 'Commands'" }
$script:failed = @()

function Invoke-Report([string]$Tool, [string]$File, [string]$Title, [switch]$Gate) {
    $reportArgs = @("scripts\security_report.py", $Tool, $File, "--title", $Title)
    if ($Gate) { $reportArgs += "--gate" }
    $env:PYTHONIOENCODING = "utf-8"
    & $python @reportArgs
    if ($LASTEXITCODE -ne 0) { $script:failed += $Title }
}

function Invoke-Semgrep {
    Write-Host "`n== semgrep ($SemgrepImage)" -ForegroundColor Cyan
    git rev-parse --verify --quiet "$Baseline^{commit}" | Out-Null
    $base = if ($LASTEXITCODE -eq 0) { (git merge-base $Baseline HEAD).Trim() } else { "" }
    $scan = "semgrep scan --metrics=off --disable-version-check --quiet $SemgrepRules --json"
    $cmd = "git config --global --add safe.directory /src && " +
           "$scan --output .security/semgrep-all.json && " +
           $(if ($base) { "$scan --baseline-commit $base --output .security/semgrep-new.json" }
             else { "cp .security/semgrep-all.json .security/semgrep-new.json" })
    docker run --rm -v "${root}:/src" -w /src $SemgrepImage sh -c $cmd
    if ($LASTEXITCODE -ne 0) { throw "semgrep did not run (exit $LASTEXITCODE)" }
    Invoke-Report semgrep "$out\semgrep-all.json" "semgrep - whole repo (report)"
    Invoke-Report semgrep "$out\semgrep-new.json" "semgrep - new over $Baseline (blocking)" -Gate
}

function Invoke-Bandit {
    Write-Host "`n== bandit (pre-commit hooks, pinned)" -ForegroundColor Cyan
    & $python -m pre_commit run bandit --all-files
    if ($LASTEXITCODE -ne 0) { $script:failed += "bandit (-ll -ii)" }
}

function Invoke-Deps {
    Write-Host "`n== dependencies" -ForegroundColor Cyan
    $deps = Join-Path $out "deps"
    New-Item -ItemType Directory -Force "$deps\python", "$deps\web" | Out-Null
    # The platform's packages as installed in .venv (the scanners live elsewhere).
    $req = & $python -m pip freeze --exclude-editable
    [IO.File]::WriteAllLines("$deps\python\requirements.txt", $req)
    Copy-Item web\package.json, web\package-lock.json "$deps\web\"

    $tools = Join-Path $out "tools"
    $pipAudit = Join-Path $tools "Scripts\pip-audit.exe"
    if (-not (Test-Path $pipAudit)) {
        uv venv --quiet --python 3.11 $tools
        $env:VIRTUAL_ENV = $tools; uv pip install --quiet "pip-audit==$PipAuditVersion"
        Remove-Item Env:VIRTUAL_ENV
    }
    & $pipAudit -r "$deps\python\requirements.txt" --no-deps --disable-pip `
        --progress-spinner off -f json -o "$out\pip-audit.json" 2>$null
    Invoke-Report pip-audit "$out\pip-audit.json" "pip-audit (report)"

    Push-Location web
    npm audit --json 2>$null | Out-File -Encoding utf8 "$out\npm-audit.json"
    Pop-Location
    Invoke-Report npm "$out\npm-audit.json" "npm audit (web/)" -Gate

    docker run --rm -v "${out}:/scan" -v "${out}\trivy-cache:/root/.cache/trivy" $TrivyImage `
        fs --quiet --scanners vuln --format json --output /scan/trivy-deps.json /scan/deps
    Invoke-Report trivy "$out\trivy-deps.json" "trivy fs (dependencies)" -Gate
}

function Invoke-Infra {
    Write-Host "`n== infra" -ForegroundColor Cyan
    docker run --rm -v "${root}:/src" -v "${out}\trivy-cache:/root/.cache/trivy" $TrivyImage `
        config --quiet --format json --output /src/.security/trivy-config.json /src/infra
    Invoke-Report trivy "$out\trivy-config.json" "trivy config (infra/)" -Gate
    docker run --rm -v "${root}:/src" -w /src $CheckovImage -d infra --skip-download `
        --compact --quiet -o json | Out-File -Encoding utf8 "$out\checkov.json"
    Invoke-Report checkov "$out\checkov.json" "checkov (report)"
}

$started = Get-Date
if ($steps -contains "semgrep") { Invoke-Semgrep }
if ($steps -contains "bandit") { Invoke-Bandit }
if ($steps -contains "deps") { Invoke-Deps }
if ($steps -contains "infra") { Invoke-Infra }
$took = [int]((Get-Date) - $started).TotalSeconds

if ($script:failed.Count) {
    Write-Host "`nBlocked ($took s): $($script:failed -join '; ')" -ForegroundColor Red
    Write-Host "Fix it, or mark a false positive with its reason (docs/SECURITY.md)."
    exit 1
}
Write-Host "`nNo blocking finding ($took s). Reports: .security\" -ForegroundColor Green
