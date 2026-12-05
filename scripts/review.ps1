<#
.SYNOPSIS
  Run a non-interactive review of the current branch against docs/REVIEW_CHECKLIST.md.

.DESCRIPTION
  The reviewer reads `git diff <Base>...HEAD` itself, read-only, and its answer is appended
  to reviews/<branch>.md as "Round N" (`/` in the branch name becomes `-`). Commit that file
  in the PR. At most 3 rounds in total (the initial review plus two fix rounds); a branch
  reviewed by claude may additionally get up to 3 owed Codex rounds (AGENTS.md).

  -Reviewer codex  (default) Codex CLI. If Codex fails because of its usage limit, the
                   review falls back to claude automatically.
  -Reviewer claude Claude Code headless (`claude -p`): a fresh session with no context from
                   the author, limited to read-only tools. Temporary reviewer while Codex is
                   unavailable; see AGENTS.md for when a later Codex review is mandatory.

.EXAMPLE
  powershell -File scripts/review.ps1
  powershell -File scripts/review.ps1 -Reviewer claude
#>
param(
    [ValidateSet("codex", "claude")]
    [string]$Reviewer = "codex",
    [string]$Base = "main"
)
$ErrorActionPreference = "Stop"
$utf8 = New-Object System.Text.UTF8Encoding($false)

$root = (git rev-parse --show-toplevel).Trim()
Set-Location $root

$branch = (git rev-parse --abbrev-ref HEAD).Trim()
if ($branch -eq "main" -or $branch -eq "HEAD") {
    Write-Error "Run the review from a feature branch, not '$branch'."
}
if (git status --porcelain -- . ":(exclude)reviews") {
    Write-Error "Commit your changes first: the reviewer reads committed history ($Base...HEAD)."
}

$reviewDir = Join-Path $root "reviews"
New-Item -ItemType Directory -Force $reviewDir | Out-Null
$reviewFile = Join-Path $reviewDir (($branch -replace "/", "-") + ".md")
$sections = ""
if (Test-Path $reviewFile) {
    $existing = [IO.File]::ReadAllText($reviewFile, $utf8)
    $idx = $existing.IndexOf("## Round ")
    if ($idx -ge 0) { $sections = $existing.Substring($idx).TrimEnd() }
}

function Get-RoundsBy([string]$name) {
    return ([regex]::Matches($sections, "(?m)^_Reviewer: $name\b")).Count
}

function Get-TotalRounds {
    return ([regex]::Matches($sections, "(?m)^## Round \d+")).Count
}

$prompt = [IO.File]::ReadAllText((Join-Path $root "scripts/review_prompt.md"), $utf8).Replace("{BASE}", $Base)
$tmp = [IO.Path]::GetTempPath()
$id = [guid]::NewGuid().ToString("N")
$promptFile = Join-Path $tmp "review-prompt-$id.md"
$outFile = Join-Path $tmp "review-out-$id.md"
$logFile = Join-Path $tmp "review-log-$id.txt"
[IO.File]::WriteAllText($promptFile, $prompt, $utf8)

function Invoke-Codex {
    # Returns "ok", "limit" or "error". The prompt goes through stdin: PowerShell 5.1 mangles
    # quotes in long native arguments. approval_policy=never because exec mode cannot answer
    # approval prompts; the read-only sandbox still prevents any write.
    if (-not (Get-Command codex -ErrorAction SilentlyContinue)) {
        Write-Warning "Codex CLI not found (npm i -g @openai/codex)."
        return "error"
    }
    cmd /c "codex exec --sandbox read-only -c approval_policy=never --ephemeral --color never -C `"$root`" -o `"$outFile`" - < `"$promptFile`" > `"$logFile`" 2>&1"
    $code = $LASTEXITCODE
    $log = if (Test-Path $logFile) { [IO.File]::ReadAllText($logFile, $utf8) } else { "" }
    if ($code -eq 0 -and (Test-Path $outFile) -and (Get-Item $outFile).Length -gt 0) { return "ok" }
    # Codex's own quota error, e.g. "You've hit your usage limit. Upgrade to Plus ...".
    if ($log -match "hit your usage limit") {
        Write-Warning ("Codex output:`n" + ($log -split "`n" | Where-Object { $_ -match "ERROR" } |
            Select-Object -Last 2 | Out-String))
        return "limit"
    }
    Write-Warning ("codex exec failed (exit $code):`n" + ($log -split "`n" | Select-Object -Last 15 | Out-String))
    return "error"
}

function Invoke-Claude {
    # Fresh headless session: no context from the author; read-only tools plus git read commands.
    if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
        Write-Warning "Claude Code CLI not found."
        return "error"
    }
    $tools = "Read,Grep,Glob,Bash(git diff:*),Bash(git log:*),Bash(git show:*)"
    cmd /c "claude -p --no-session-persistence --tools Read,Grep,Glob,Bash --allowedTools `"$tools`" < `"$promptFile`" > `"$outFile`" 2> `"$logFile`""
    $code = $LASTEXITCODE
    if ($code -eq 0 -and (Test-Path $outFile) -and (Get-Item $outFile).Length -gt 0) { return "ok" }
    $log = if (Test-Path $logFile) { [IO.File]::ReadAllText($logFile, $utf8) } else { "" }
    Write-Warning "claude -p failed (exit $code): $log"
    return "error"
}

$used = $Reviewer
$note = ""
try {
    if ($Reviewer -eq "codex") {
        # Normal cycle: 3 rounds in total (review + two fix rounds). A branch that claude
        # reviewed while Codex was out of quota may still get its owed Codex rounds (max 3).
        $codexRounds = Get-RoundsBy "codex"
        $catchUp = (Get-RoundsBy "claude") -gt 0
        if ($codexRounds -ge 3 -or ((Get-TotalRounds) -ge 3 -and -not $catchUp)) {
            Write-Error "Round limit reached. List what is left in the PR description."
        }
        Write-Host "Codex review of $branch against $Base ..."
        $result = Invoke-Codex
        if ($result -eq "limit") {
            Write-Warning "Codex hit its usage limit; falling back to the claude reviewer."
            $used = "claude"
            $note = " (fallback: Codex usage limit)"
        } elseif ($result -ne "ok") {
            Write-Error "Codex review failed. If it asks you to log in, run: codex login"
        }
    }
    if ($used -eq "claude") {
        if ((Get-TotalRounds) -ge 3) {
            $why = if ($note) { " Codex could not run (usage limit), and" } else { "" }
            Write-Error "Round limit reached:$why claude already ran 3 rounds. List what is left in the PR description."
        }
        Write-Host "Claude review of $branch against $Base (fresh session) ..."
        if ((Invoke-Claude) -ne "ok") { Write-Error "Claude review failed." }
    }
    $body = [IO.File]::ReadAllText($outFile, $utf8).Trim()
} finally {
    Remove-Item $promptFile, $outFile, $logFile -ErrorAction SilentlyContinue
}

$round = ([regex]::Matches($sections, "(?m)^## Round \d+")).Count + 1
$head = (git rev-parse --short HEAD).Trim()
$stamp = (Get-Date).ToString("yyyy-MM-dd HH:mm")
$section = "## Round $round`n`n_Reviewer: $used$note - $Base...$head on $stamp._`n`n$body"
$sections = if ($sections) { "$sections`n`n$section" } else { $section }

# Header: who reviewed, and whether the Codex review is still owed (AGENTS.md).
$reviewers = @("codex", "claude") | Where-Object { (Get-RoundsBy $_) -gt 0 }
$header = "# Review: $branch`n`n**Reviewed by:** $($reviewers -join ', ')  `n**Checklist:** docs/REVIEW_CHECKLIST.md"
if ((Get-RoundsBy "codex") -eq 0) {
    $header += "`n`n> **Codex review pending.** Reviewed by claude only. Re-run with ``-Reviewer codex`` " +
               "once the Codex limit resets; mandatory if this PR touches auth, " +
               "permissions or tokens (AGENTS.md)."
}
[IO.File]::WriteAllText($reviewFile, "$header`n`n$sections`n", $utf8)
Write-Host "Saved $reviewFile (round $round, reviewer: $used)"
