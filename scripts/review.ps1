<#
.SYNOPSIS
  Independent, non-interactive review of the current branch against docs/REVIEW_CHECKLIST.md.

.DESCRIPTION
  The reviewer's answer is appended to reviews/<branch>.md as "Round N" (`/` in the branch
  name becomes `-`). Commit that file: the pre-push gate (scripts/review_gate.py) refuses a
  push whose code commits are not covered by a committed round. At most 3 rounds per branch
  (review + two fix rounds); a branch may additionally get up to 3 owed Codex rounds.

  Reviewers are tried in order; a usage/rate limit, timeout, missing CLI or malformed answer
  moves on to the next one. The chain comes from env (or .env, REVIEW_* keys only):

    feat|fix/backend-*  REVIEW_MODEL_BACKEND           opencode/deepseek-v4.1-flash-free
                        REVIEW_MODEL_BACKEND_FALLBACK  opencode/mimo-v2.6-flash-free
                        gemini/<REVIEW_MODEL_GEMINI>   gemini-3.8-flash (google-genai)
                        claude/<REVIEW_MODEL_CLAUDE>   claude -p, read-only tools
    feat|fix/web-*      REVIEW_MODEL_WEB               claude (= claude/<REVIEW_MODEL_CLAUDE>)
                        REVIEW_MODEL_WEB_FALLBACK      opencode/mimo-v2.6-flash-free

  A reviewer is never the model that wrote the code: candidates equal to
  REVIEW_AUTHOR_MODEL_BACKEND / REVIEW_AUTHOR_MODEL_WEB are skipped.

  Fails closed: if every reviewer fails, nothing is written and the script exits 1 with the
  reason for each one. If opencode or codex asks for an interactive login, it stops at once
  (log in yourself, then re-run). The file header records who reviewed and why it moved on.

  -Reviewer codex|opencode|claude|gemini runs only that reviewer (no fallback), e.g. the owed
  Codex review: powershell -File scripts/review.ps1 -Reviewer codex

.EXAMPLE
  powershell -File scripts/review.ps1
  powershell -File scripts/review.ps1 -Reviewer codex
#>
param(
    [ValidateSet("auto", "opencode", "gemini", "claude", "codex")]
    [string]$Reviewer = "auto",
    [string]$Base = "",    # default: origin/main (what the pre-push gate compares with), else main
    [switch]$Gate          # called by the pre-push gate
)
$ErrorActionPreference = "Stop"
$utf8 = New-Object System.Text.UTF8Encoding($false)

$root = (git rev-parse --show-toplevel).Trim()
Set-Location $root
if (-not $Base) {
    git rev-parse --verify --quiet origin/main 2>$null | Out-Null
    $Base = if ($LASTEXITCODE -eq 0) { "origin/main" } else { "main" }
}

function Fail([string]$message) {
    [Console]::Error.WriteLine("")
    [Console]::Error.WriteLine("REVIEW FAILED: $message")
    if ($Gate) { [Console]::Error.WriteLine("The push is blocked.") }
    exit 1
}

$branch = (git rev-parse --abbrev-ref HEAD).Trim()
if ($branch -eq "main" -or $branch -eq "HEAD") { Fail "run the review from a feature branch, not '$branch'." }
if (git status --porcelain -- . ":(exclude)reviews") {
    Fail "commit your changes first: the reviewer reads committed history ($Base...HEAD)."
}

# --- settings: process env first, then REVIEW_* keys from .env (no other key is read) ----------
$dotenv = @{}
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
    foreach ($line in [IO.File]::ReadAllLines($envFile, $utf8)) {
        if ($line -match '^\s*(REVIEW_[A-Z_]+)\s*=\s*(.*?)\s*$') { $dotenv[$Matches[1]] = $Matches[2].Trim('"', "'") }
    }
}
function Setting([string]$name, [string]$default) {
    $v = [Environment]::GetEnvironmentVariable($name)
    if ($v) { return $v }
    if ($dotenv.ContainsKey($name) -and $dotenv[$name]) { return $dotenv[$name] }
    return $default
}
$timeoutSec = [int](Setting "REVIEW_TIMEOUT_SEC" "900")
$claudeModel = Setting "REVIEW_MODEL_CLAUDE" "claude-sonnet-5-5"
$geminiModel = Setting "REVIEW_MODEL_GEMINI" "gemini-3.8-flash"
$isWeb = $branch -match '^(feat|fix)/web-'

function Normalize-Spec([string]$spec) {
    if ($spec -eq "claude") { return "claude/$claudeModel" }
    if ($spec -eq "gemini") { return "gemini/$geminiModel" }
    return $spec
}
if ($isWeb) {
    $author = Setting "REVIEW_AUTHOR_MODEL_WEB" ""
    $chain = @((Setting "REVIEW_MODEL_WEB" "claude"), (Setting "REVIEW_MODEL_WEB_FALLBACK" "opencode/mimo-v2.6-flash-free"))
} else {
    $author = Setting "REVIEW_AUTHOR_MODEL_BACKEND" "claude-opus-5-5"
    $chain = @((Setting "REVIEW_MODEL_BACKEND" "opencode/deepseek-v4.1-flash-free"),
               (Setting "REVIEW_MODEL_BACKEND_FALLBACK" "opencode/mimo-v2.6-flash-free"),
               "gemini", "claude")
}
$chain = @($chain | ForEach-Object { Normalize-Spec $_ })
if ($Reviewer -ne "auto") {
    $pick = @($chain | Where-Object { $_ -like "$Reviewer*" } | Select-Object -First 1)
    $chain = if ($pick.Count) { $pick } elseif ($Reviewer -eq "codex") { @("codex") } else { @(Normalize-Spec $Reviewer) }
}
# Specs go into a cmd line: allow only model-id characters.
foreach ($spec in $chain) {
    if ($spec -notmatch '^[A-Za-z0-9._:/-]+$') { Fail "reviewer model '$spec' has characters a model id cannot have (check REVIEW_* in .env)." }
}

# --- existing rounds -----------------------------------------------------------------------------
$reviewDir = Join-Path $root "reviews"
New-Item -ItemType Directory -Force $reviewDir | Out-Null
$reviewFile = Join-Path $reviewDir (($branch -replace "/", "-") + ".md")
$sections = ""
if (Test-Path $reviewFile) {
    $existing = [IO.File]::ReadAllText($reviewFile, $utf8)
    $idx = $existing.IndexOf("## Round ")
    if ($idx -ge 0) { $sections = $existing.Substring($idx).TrimEnd() }
}
$total = ([regex]::Matches($sections, "(?m)^## Round \d+")).Count
$codexRounds = ([regex]::Matches($sections, "(?m)^_Reviewer: codex\b")).Count
if ($Reviewer -eq "codex") {
    if ($codexRounds -ge 3) { Fail "Codex already ran 3 rounds on this branch." }
} elseif ($total - $codexRounds -ge 3) {
    Fail "round limit reached (3 rounds). List what is left under 'Remaining review findings' in the PR, and ask the owner about any blocker/major."
}

# --- inputs for the reviewers --------------------------------------------------------------------
$prompt = [IO.File]::ReadAllText((Join-Path $root "scripts/review_prompt.md"), $utf8).Replace("{BASE}", $Base)
$work = Join-Path ([IO.Path]::GetTempPath()) ("review-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory $work | Out-Null
$promptFile = Join-Path $work "review-prompt.md"
$diffFile = Join-Path $work "change-under-review.diff"
$inlineFile = Join-Path $work "review-prompt-with-diff.md"
$outFile = Join-Path $work "out.md"
$bodyFile = Join-Path $work "body.md"
$logFile = Join-Path $work "log.txt"
[IO.File]::WriteAllText($promptFile, $prompt, $utf8)
# cmd redirection keeps git's UTF-8 bytes (PowerShell 5.1 would re-encode them).
cmd /c "git log --oneline $Base..HEAD > `"$diffFile`" && git diff -U10 $Base...HEAD -- . `":(exclude)reviews`" >> `"$diffFile`""
if ($LASTEXITCODE -ne 0) { Fail "could not compute git diff $Base...HEAD." }
# claude -p gets the diff inline, so it needs no shell at all.
[IO.File]::WriteAllText($inlineFile, $prompt + "`n`n===== The change under review (git log + git diff) =====`n" +
    [IO.File]::ReadAllText($diffFile, $utf8), $utf8)

$python = @((Join-Path $root ".venv/Scripts/python.exe"), (Join-Path $root ".venv/bin/python")) |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $python) { $python = "python" }

$limitPattern = "(?i)free usage limit|usage limit|rate.?limit|quota|RESOURCE_EXHAUSTED|status.?code.?429|too many requests"
# Only the CLIs that sign in interactively (opencode, codex) are watched for a login prompt.
$loginPattern = "(?i)opencode auth login|codex login|not logged in|please log ?in|run .{0,20}auth login"
$noLogin = "(?!x)x"     # matches nothing

function Read-Shared([string]$path) {
    if (-not (Test-Path $path)) { return "" }
    $fs = [IO.File]::Open($path, "Open", "Read", "ReadWrite")
    try { return (New-Object IO.StreamReader($fs, $utf8)).ReadToEnd() } finally { $fs.Dispose() }
}

function Stop-Tree([Diagnostics.Process]$proc) {
    # Kill the reviewer and its children. The process may exit on its own between the check
    # and the kill, so taskkill can fail: run it through cmd (its stderr must not become a
    # PowerShell error under -ErrorAction Stop), then make sure the process is gone.
    cmd /c "taskkill /T /F /PID $($proc.Id) >NUL 2>&1"
    try { if (-not $proc.WaitForExit(10000)) { $proc.Kill() } } catch { }
}

function One-Line([string]$text) {
    # Failure reasons go into the review file's reviewer line, which the gate reads line by
    # line: no CR/LF (Python on Windows writes CRLF to stderr), bounded length.
    $flat = ($text -replace "[\r\n]+", " " -replace "\s{2,}", " ").Trim()
    return $flat.Substring(0, [Math]::Min(300, $flat.Length))
}

function Run-Watched([string]$cmdLine, [string]$watchFile, [string]$loginPattern = $noLogin) {
    # Runs cmd /c <cmdLine> with a timeout. Some CLIs (opencode) only log a usage limit and then
    # keep retrying, so the log is watched and the process killed as soon as a limit or login
    # prompt shows up. Returns @{ status = ok|limit|login|timeout|error; code = exit code }.
    $psi = New-Object Diagnostics.ProcessStartInfo "cmd.exe", "/d /s /c `"$cmdLine`""
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $p = [Diagnostics.Process]::Start($psi)
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    $status = $null
    while (-not $p.WaitForExit(2000)) {
        $log = Read-Shared $watchFile
        if ($log -match $loginPattern) { $status = "login" }
        elseif ($log -match $limitPattern) { $status = "limit" }
        elseif ((Get-Date) -gt $deadline) { $status = "timeout" }
        if ($status) { Stop-Tree $p; break }
    }
    if ($status) { return @{ status = $status; code = -1 } }
    $log = Read-Shared $watchFile
    if ($p.ExitCode -ne 0 -and $log -match $loginPattern) { return @{ status = "login"; code = $p.ExitCode } }
    if ($p.ExitCode -ne 0 -and $log -match $limitPattern) { return @{ status = "limit"; code = $p.ExitCode } }
    return @{ status = $(if ($p.ExitCode -eq 0) { "ok" } else { "error" }); code = $p.ExitCode }
}

function Get-ReviewBody {
    # The answer from "### Verdict" on, without ANSI colours; $null unless the pre-push gate
    # can read every finding (same parser: review_gate.py --check-body), so a malformed answer
    # moves on to the next reviewer instead of slipping through the gate.
    $text = Read-Shared $outFile
    $text = [regex]::Replace($text, "\x1b\[[0-9;?]*[A-Za-z]", "")
    $i = $text.IndexOf("### Verdict")
    if ($i -lt 0 -or $text.IndexOf("### Findings", $i) -lt 0) { return $null }
    $body = $text.Substring($i).Trim()
    [IO.File]::WriteAllText($bodyFile, $body, $utf8)
    & $python (Join-Path $root "scripts/review_gate.py") --check-body $bodyFile 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    return $body
}

function Invoke-Reviewer([string]$spec) {
    # Returns @{ status; detail }. Each reviewer only reads: opencode uses the deny-all agent
    # in .opencode/agents/reviewer.md, claude gets read-only tools, codex a read-only sandbox,
    # gemini only receives text.
    Remove-Item $outFile, $logFile -ErrorAction SilentlyContinue
    if ($spec -eq "codex") {
        if (-not (Get-Command codex -ErrorAction SilentlyContinue)) { return @{ status = "error"; detail = "Codex CLI not installed" } }
        $r = Run-Watched "codex exec --sandbox read-only -c approval_policy=never --ephemeral --color never -C `"$root`" -o `"$outFile`" - < `"$promptFile`" > `"$logFile`" 2>&1" $logFile $loginPattern
    } elseif ($spec -like "claude/*") {
        if (-not (Get-Command claude -ErrorAction SilentlyContinue)) { return @{ status = "error"; detail = "Claude Code CLI not installed" } }
        $model = $spec.Substring(7)
        # No shell: the diff is in the prompt. Read rules also cover Grep and Glob; .env (any
        # depth, relative or absolute) is denied so an injected instruction cannot copy secrets.
        $deny = "Read(./.env) Read(./.env.*) Read(**/.env) Read(**/.env.*) Read(//**/.env) Read(//**/.env.*)"
        $denyArgs = ($deny -split " " | ForEach-Object { "`"$_`"" }) -join " "
        $r = Run-Watched "claude -p --model $model --no-session-persistence --tools Read,Grep,Glob --allowedTools Read,Grep,Glob --disallowedTools $denyArgs < `"$inlineFile`" > `"$outFile`" 2> `"$logFile`"" $logFile
    } elseif ($spec -like "gemini/*") {
        $model = $spec.Substring(7)
        $r = Run-Watched "`"$python`" `"$root/scripts/review_gemini.py`" --prompt `"$promptFile`" --diff `"$diffFile`" --model $model --out `"$outFile`" 2> `"$logFile`"" $logFile
        if ($r.code -eq 4) { return @{ status = "error"; detail = "GEMINI_API_KEY not set" } }
        if ($r.code -eq 3) { $r.status = "limit" }
    } else {
        if (-not (Get-Command opencode -ErrorAction SilentlyContinue)) { return @{ status = "error"; detail = "opencode CLI not installed" } }
        $msg = "Review this change. Follow the instructions in the attached review-prompt.md; the attached change-under-review.diff is the change under review."
        $r = Run-Watched "opencode run `"$msg`" -m $spec --agent reviewer --dir `"$root`" --print-logs --log-level WARN -f `"$promptFile`" -f `"$diffFile`" < NUL > `"$outFile`" 2> `"$logFile`"" $logFile $loginPattern
    }
    if ($r.status -ne "ok") {
        $detail = switch ($r.status) {
            "limit"   { "usage/rate limit reached" }
            "login"   { "asks for an interactive login" }
            "timeout" { "no answer within $timeoutSec s" }
            default   { "exited with code $($r.code)" }
        }
        $tail = ((Read-Shared $logFile) -split "\r?\n|\r" | Where-Object { $_ -match "\S" } | Select-Object -Last 3) -join " | "
        if ($r.status -eq "error" -and $tail) { $detail += ": " + $tail }
        return @{ status = $r.status; detail = (One-Line $detail) }
    }
    $body = Get-ReviewBody
    if (-not $body) { return @{ status = "error"; detail = "answer is not a readable review (needs '### Verdict' and tagged '### Findings')" } }
    return @{ status = "ok"; detail = ""; body = $body }
}

function Model-Of([string]$spec) { return ($spec -split "/")[-1] }

# --- run the chain -------------------------------------------------------------------------------
$attempts = New-Object System.Collections.Generic.List[string]
$used = $null
$body = $null
$treeBefore = (git status --porcelain --untracked-files=all | Out-String)
try {
    foreach ($spec in $chain) {
        if ($author -and ((Model-Of $spec) -eq (Model-Of $author))) {
            $attempts.Add("${spec}: skipped, same model as the author ($author)")
            continue
        }
        Write-Host "Reviewing $branch against $Base with $spec ..."
        $res = Invoke-Reviewer $spec
        if ((git status --porcelain --untracked-files=all | Out-String) -ne $treeBefore) {
            Fail "the reviewer $spec changed files in the working tree. Nothing was recorded; check git status."
        }
        if ($res.status -eq "ok") { $used = $spec; $body = $res.body; break }
        $attempts.Add("${spec}: $($res.detail)")
        Write-Warning "$spec failed: $($res.detail)"
        if ($res.status -eq "login") {
            $tool = ($spec -split "/")[0]
            Fail "$spec $($res.detail). Log in yourself (e.g. '$tool auth login' / 'codex login') and run the review again."
        }
    }
} finally {
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}
if (-not $used) {
    Fail ("no reviewer completed, so nothing was recorded.`n  " + ($attempts -join "`n  ") +
          "`nWait for the limit to reset, fix the reviewer setup (REVIEW_* in .env), or run one reviewer with -Reviewer.")
}

# --- record the round ----------------------------------------------------------------------------
$round = $total + 1
$head = (git rev-parse --short=12 HEAD).Trim()
$stamp = (Get-Date).ToString("yyyy-MM-dd HH:mm")
$tool = ($used -split "/")[0]
$why = if ($attempts.Count) { "; after " + ($attempts -join ", ") } else { "" }
$why = ($why -replace "[\r\n]+", " ") -replace " - ", " / "   # one line; keep the gate's " - <base>...<sha> on " anchor unique
$section = "## Round $round`n`n_Reviewer: $tool ($used$why) - $Base...$head on $stamp._`n`n$body"
$sections = if ($sections) { "$sections`n`n$section" } else { $section }

# Header: who reviewed each round, and why the latest round moved down the chain.
$who = [regex]::Matches($sections, "(?m)^## Round (\d+)\s*\n\s*\n_Reviewer: (\S+) \(([^;)]*)") |
    ForEach-Object { "round $($_.Groups[1].Value): $($_.Groups[2].Value) ($($_.Groups[3].Value))" }
$header = "# Review: $branch`n`n**Reviewed by:** $($who -join '; ')  `n**Checklist:** docs/REVIEW_CHECKLIST.md"
if ($attempts.Count) { $header += "  `n**Round $round moved to ${used}:** $($attempts -join '; ')" }
[IO.File]::WriteAllText($reviewFile, "$header`n`n$sections`n", $utf8)
Write-Host "Saved $reviewFile (round $round, reviewer: $used). Commit it with the branch."
