<#
.SYNOPSIS
  The Security workflow's checks on this machine (docs/SECURITY.md).

.DESCRIPTION
  Same tools, versions and verdicts as .github/workflows/security.yml:
    semgrep  whole repo (report) + what this branch adds over -Baseline (ERROR blocks)
    bandit   app/ api/ agents/ workflows/ (report) + Medium+/Medium+ in the files this branch
             changes over -Baseline (the hook's -ll -ii)
    deps     pip-audit (report), pnpm audit (high blocks), trivy fs (HIGH/CRITICAL block)
    infra    trivy config (HIGH/CRITICAL block), checkov (report)
    schemathesis  only with -Only: the weekly API fuzzing against a local API on its own
             SQLite file and port (scripts/schemathesis_local.py; your database is untouched)
  Tools that are not Python run from official Docker images pinned by digest (nothing to install
  on Windows); pip-audit and bandit get their own venv in .security\tools (never .venv).
  No code leaves the machine. Reports land in .security\ (git-ignored); each run deletes
  the previous reports first. Like CI, "this branch" means committed work: run it on a clean
  tree (commit or stash first). semgrep's baseline pass checks out the baseline commit inside
  the mounted working tree.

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
$unknown = $steps | Where-Object { $_ -notin @("semgrep", "bandit", "deps", "infra", "schemathesis") }
if ($unknown) { Write-Error "Unknown -Only value(s): $($unknown -join ', ')"; exit 2 }
# Continue, not Stop: Windows PowerShell 5.1 turns a native tool's stderr (pip-audit's
# warnings) into a terminating error. Native exit codes are checked where they matter.
$ErrorActionPreference = "Continue"

# Keep in step with .github/workflows/security.yml.
$SemgrepImage = "semgrep/semgrep:1.188.0@sha256:6b9720fe4840fd9469f9189ce61a8cfa5ff6200c786e7ef5a822c3ec58f880c8"
$TrivyImage = "aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36"
$CheckovImage = "bridgecrew/checkov:3.4.14@sha256:3f1d4443b31f76a125764803a786f1370a0fe84627d531e8890b7b5d35f73511"
$PipAuditVersion = "2.10.1"
$BanditVersion = "1.9.4"
$SemgrepRules = "--config p/python --config p/typescript --config p/owasp-top-ten " +
                "--config p/docker-compose --config p/github-actions"

$root = (git rev-parse --show-toplevel).Trim()
Set-Location $root
$out = Join-Path $root ".security"
New-Item -ItemType Directory -Force $out | Out-Null
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "No .venv: see CLAUDE.md 'Commands'" }
$script:failed = @()

function Invoke-Report([string]$Tool, [string]$File, [string]$Title, [switch]$Gate,
                       [string]$OnlyPaths = "") {
    $reportArgs = @("scripts\security_report.py", $Tool, $File, "--title", $Title)
    if ($Gate) { $reportArgs += "--gate" }
    if ($OnlyPaths) { $reportArgs += @("--only-paths", $OnlyPaths) }
    $env:PYTHONIOENCODING = "utf-8"
    & $python @reportArgs
    if ($LASTEXITCODE -ne 0) { $script:failed += $Title }
}

function Get-Base {
    # The merge base with -Baseline (like CI's PR baseline), or "" when it does not exist.
    git rev-parse --verify --quiet "$Baseline^{commit}" | Out-Null
    if ($LASTEXITCODE -eq 0) { return (git merge-base $Baseline HEAD).Trim() }
    return ""
}

function Get-Tool([string]$Exe, [string]$Package) {
    # pip-audit and bandit in .security\tools, pinned; never in the platform's .venv.
    $tools = Join-Path $out "tools"
    $path = Join-Path $tools "Scripts\$Exe.exe"
    if (-not (Test-Path $path)) {
        if (-not (Test-Path $tools)) { uv venv --quiet --python 3.11 $tools }
        $env:VIRTUAL_ENV = $tools; uv pip install --quiet $Package
        Remove-Item Env:VIRTUAL_ENV
    }
    return $path
}

function Test-Ran([string]$Tool, [int]$Highest = 0, [string]$ErrFile = "") {
    # A tool that crashed is never a pass: exit codes above $Highest mean it did not finish
    # (bandit, pip-audit and checkov exit 1 when they find something). Shows why.
    if ($LASTEXITCODE -gt $Highest) {
        $script:failed += "$Tool did not run (exit $LASTEXITCODE)"
        if ($ErrFile -and (Test-Path $ErrFile)) {
            Write-Host "$Tool stderr (last lines, full: $ErrFile):" -ForegroundColor Red
            Get-Content $ErrFile -Tail 15 | ForEach-Object { Write-Host "  $_" }
        }
    }
}

function Invoke-Semgrep {
    Write-Host "`n== semgrep ($SemgrepImage)" -ForegroundColor Cyan
    # The baseline pass checks out the baseline commit inside the mounted tree.
    if (git status --porcelain --untracked-files=no) {
        $script:failed += "semgrep not run: commit or stash your changes first"
        Write-Host "semgrep needs a clean tree (tracked files); nothing scanned." -ForegroundColor Red
        return
    }
    $base = Get-Base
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
    Write-Host "`n== bandit $BanditVersion" -ForegroundColor Cyan
    $bandit = Get-Tool bandit "bandit==$BanditVersion"
    & $bandit -q -r app api agents workflows -f json -o "$out\bandit.json" 2> "$out\bandit.err"
    Test-Ran bandit 1 "$out\bandit.err"
    $base = Get-Base
    $changed = ""
    if ($base) {
        $changed = "$out\changed.txt"
        [IO.File]::WriteAllLines($changed, [string[]](git diff --name-only $base HEAD))
    }
    Invoke-Report bandit "$out\bandit.json" "bandit" -Gate -OnlyPaths $changed
}

function Invoke-Deps {
    Write-Host "`n== dependencies" -ForegroundColor Cyan
    $deps = Join-Path $out "deps"
    New-Item -ItemType Directory -Force "$deps\python", "$deps\web" | Out-Null
    # The platform's packages as installed in .venv (the scanners live elsewhere).
    $req = & $python -m pip freeze --exclude-editable
    [IO.File]::WriteAllLines("$deps\python\requirements.txt", $req)
    Copy-Item web\package.json, web\pnpm-lock.yaml "$deps\web\"

    $pipAudit = Get-Tool pip-audit "pip-audit==$PipAuditVersion"
    & $pipAudit -r "$deps\python\requirements.txt" --no-deps --disable-pip `
        --progress-spinner off -f json -o "$out\pip-audit.json" 2> "$out\pip-audit.err"
    Test-Ran pip-audit 1 "$out\pip-audit.err"
    Invoke-Report pip-audit "$out\pip-audit.json" "pip-audit (report)"

    Push-Location web
    # The pnpm pinned in web/package.json (corepack); reads web/pnpm-lock.yaml, installs nothing.
    $env:COREPACK_ENABLE_DOWNLOAD_PROMPT = "0"
    # Exit 1 = advisories found (the report judges them). Above 1, corepack/pnpm missing, or
    # no JSON at all = the audit did not run: a failure with its stderr, never an empty report.
    $global:LASTEXITCODE = 0
    Remove-Item "$out\pnpm-audit.json", "$out\pnpm-audit.err" -ErrorAction SilentlyContinue
    try {
        corepack pnpm audit --json 2> "$out\pnpm-audit.err" |
            Out-File -Encoding utf8 "$out\pnpm-audit.json"
    } catch {
        $global:LASTEXITCODE = 127
        "$_" | Out-File -Encoding utf8 "$out\pnpm-audit.err"
    }
    Pop-Location
    $auditJson = Get-Item "$out\pnpm-audit.json" -ErrorAction SilentlyContinue
    if ($LASTEXITCODE -lt 0 -or -not $auditJson -or $auditJson.Length -lt 10) {
        if ($LASTEXITCODE -in 0, 1 -or $LASTEXITCODE -lt 0) {
            $global:LASTEXITCODE = 127  # a crash code, or it wrote nothing: not a clean audit
        }
    }
    $before = $script:failed.Count
    Test-Ran "pnpm audit" 1 "$out\pnpm-audit.err"
    if ($script:failed.Count -eq $before) {
        Invoke-Report pnpm "$out\pnpm-audit.json" "pnpm audit (web/)" -Gate
    }

    docker run --rm -v "${out}:/scan" -v "${out}\trivy-cache:/root/.cache/trivy" $TrivyImage `
        fs --quiet --scanners vuln --format json --output /scan/trivy-deps.json /scan/deps
    Test-Ran "trivy fs"
    Invoke-Report trivy "$out\trivy-deps.json" "trivy fs (dependencies)" -Gate
}

function Invoke-Infra {
    Write-Host "`n== infra" -ForegroundColor Cyan
    docker run --rm -v "${root}:/src" -v "${out}\trivy-cache:/root/.cache/trivy" $TrivyImage `
        config --quiet --format json --output /src/.security/trivy-config.json /src/infra
    Test-Ran "trivy config"
    Invoke-Report trivy "$out\trivy-config.json" "trivy config (infra/)" -Gate
    docker run --rm -v "${root}:/src" -w /src $CheckovImage -d infra --skip-download `
        --compact --quiet -o json | Out-File -Encoding utf8 "$out\checkov.json"
    Test-Ran checkov 1
    Invoke-Report checkov "$out\checkov.json" "checkov (report)"
}

# Reports of an earlier run must never stand in for a tool that fails now.
Remove-Item "$out\*.json", "$out\*.err", "$out\changed.txt" -ErrorAction SilentlyContinue
$started = Get-Date
if ($steps -contains "semgrep") { Invoke-Semgrep }
if ($steps -contains "bandit") { Invoke-Bandit }
if ($steps -contains "deps") { Invoke-Deps }
if ($steps -contains "infra") { Invoke-Infra }
if ($steps -contains "schemathesis") {
    # Not in the default set: needs the local infra up and Docker, and takes minutes.
    & $python scripts/schemathesis_local.py
    if ($LASTEXITCODE -ne 0) { $script:failed += "schemathesis" }
}
$took = [int]((Get-Date) - $started).TotalSeconds

if ($script:failed.Count) {
    Write-Host "`nBlocked ($took s): $($script:failed -join '; ')" -ForegroundColor Red
    Write-Host "Fix it, or mark a false positive with its reason (docs/SECURITY.md)."
    exit 1
}
Write-Host "`nNo blocking finding ($took s). Reports: .security\" -ForegroundColor Green
