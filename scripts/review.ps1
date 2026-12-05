<#
.SYNOPSIS
  Run a non-interactive Codex review of the current branch against docs/REVIEW_CHECKLIST.md.

.DESCRIPTION
  Codex reads `git diff <Base>...HEAD` itself (read-only sandbox) and its answer is appended
  to reviews/<branch>.md as "Round N". Commit that file in the PR. At most two fix rounds
  (rounds 1-3: the initial review plus two re-reviews after fixes).

.EXAMPLE
  powershell -File scripts/review.ps1            # next round, base = main
  powershell -File scripts/review.ps1 -Base main
#>
param(
    [string]$Base = "main"
)
$ErrorActionPreference = "Stop"

$root = (git rev-parse --show-toplevel).Trim()
Set-Location $root

$branch = (git rev-parse --abbrev-ref HEAD).Trim()
if ($branch -eq "main" -or $branch -eq "HEAD") {
    Write-Error "Run the review from a feature branch, not '$branch'."
}
if (git status --porcelain -- . ":(exclude)reviews") {
    Write-Error "Commit your changes first: Codex reviews committed history ($Base...HEAD)."
}
if (-not (Get-Command codex -ErrorAction SilentlyContinue)) {
    Write-Error "Codex CLI not found. Install it: npm i -g @openai/codex"
}

$reviewDir = Join-Path $root "reviews"
New-Item -ItemType Directory -Force $reviewDir | Out-Null
$reviewFile = Join-Path $reviewDir (($branch -replace "/", "-") + ".md")
$utf8 = New-Object System.Text.UTF8Encoding($false)

$round = 1
if (Test-Path $reviewFile) {
    $existing = [IO.File]::ReadAllText($reviewFile, $utf8)
    $round = ([regex]::Matches($existing, "(?m)^## Round \d+")).Count + 1
}
if ($round -gt 3) {
    Write-Error "Already ran 3 rounds (review + two fix rounds). List what is left in the PR description."
}

$prompt = [IO.File]::ReadAllText((Join-Path $root "scripts/review_prompt.md"), $utf8).Replace("{BASE}", $Base)
$out = Join-Path ([IO.Path]::GetTempPath()) ("codex-review-" + [guid]::NewGuid().ToString("N") + ".md")

Write-Host "Codex review round $round of $branch against $Base ..."
# Prompt goes through stdin: PowerShell 5.1 mangles quotes in long native arguments.
$OutputEncoding = $utf8
# approval_policy=never: exec mode cannot answer approval prompts; the read-only sandbox
# still prevents any write.
$prompt | codex exec --sandbox read-only -c 'approval_policy="never"' --ephemeral `
    --color never -C $root -o $out - | Out-Null
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $out)) {
    Write-Error "codex exec failed (exit $LASTEXITCODE). If it asks you to log in, run: codex login"
}

$head = (git rev-parse --short HEAD).Trim()
$stamp = (Get-Date).ToString("yyyy-MM-dd HH:mm")
$body = [IO.File]::ReadAllText($out, $utf8).Trim()
Remove-Item $out

$section = "## Round $round`n`n_Reviewed $Base...$head on $stamp by Codex._`n`n$body`n"
if ($round -eq 1) {
    $text = "# Review: $branch`n`nChecklist: docs/REVIEW_CHECKLIST.md`n`n$section"
} else {
    $text = $existing.TrimEnd() + "`n`n$section"
}
[IO.File]::WriteAllText($reviewFile, $text, $utf8)
Write-Host "Saved $reviewFile"
