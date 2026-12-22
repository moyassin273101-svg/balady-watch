<#
.SYNOPSIS
  Independent, non-interactive review of the current branch against docs/REVIEW_CHECKLIST.md.

.DESCRIPTION
  The reviewer's answer is appended to reviews/<branch>.md as "Round N" (`/` in the branch
  name becomes `-`). Commit that file: the pre-push gate (scripts/review_gate.py) refuses a
  push whose code commits are not covered by a committed round. At most 3 rounds per branch
  (review + two fix rounds); a branch may additionally get up to 3 owed Codex rounds.

  Reviewers are tried in order; a usage/rate limit, timeout, missing CLI or malformed answer
  moves on to the next one. The chain comes from env (or .env, REVIEW_* keys and GROQ_REVIEW_MODEL only):

    first, for both     coderabbit-cli                 the CodeRabbit CLI the owner installed and
                                                       signed in to (scripts/review_coderabbit.py)
    backend branches    REVIEW_MODEL_BACKEND           opencode/deepseek-v4.1-flash-free
                        REVIEW_MODEL_BACKEND_FALLBACK  opencode/mimo-v2.6-flash-free
    feat|fix/web-*      REVIEW_MODEL_WEB               opencode/deepseek-v4.1-flash-free
                        REVIEW_MODEL_WEB_FALLBACK      opencode/mimo-v2.6-flash-free
    then, for both      gemini/<REVIEW_MODEL_GEMINI>   gemini-3.8-flash (google-genai)
                        groq/<GROQ_REVIEW_MODEL>       openai/gpt-oss-120b (Groq API, httpx)
                        claude/<REVIEW_MODEL_CLAUDE>   claude -p, read-only tools; only when
                                                       the author is not a Claude model

  A reviewer is never the model that wrote the code: candidates equal to
  REVIEW_AUTHOR_MODEL_BACKEND / REVIEW_AUTHOR_MODEL_WEB are skipped. Both sides are written
  by Claude Code sessions today (the defaults), so no Claude model reviews them, whatever
  REVIEW_MODEL_* says: a claude candidate is dropped from the chain, and -Reviewer claude is
  refused. Set REVIEW_AUTHOR_MODEL_* to a non-Claude model id to get claude -p back.

  -ShowChain prints the reviewers that would be tried for this branch, one per line, and
  exits without running any (used by the tests).

  Fails closed: if every reviewer fails, nothing is written and the script exits 1 with the
  reason for each one. If opencode or codex asks for an interactive login, it stops at once
  (log in yourself, then re-run). The file header records who reviewed and why it moved on.

  -Reviewer coderabbit|codex|opencode|claude|gemini|groq runs only that reviewer (no fallback), e.g. the owed
  Codex review: powershell -File scripts/review.ps1 -Reviewer codex

  -OwnerApprove -Reason "<why>" records an OWNER APPROVAL round instead of a review: the
  owner's git user.name/email, the reason, and the commits approved (everything up to HEAD).
  The gate accepts it like a review (a later code commit needs a new round) and CI labels it
  on the PR as an owner approval, not an AI review. Only for the owner, typed in an
  interactive terminal: it refuses redirected input/output, a non-interactive session, or a
  session started by a coding agent, and asks the owner to type the branch name to confirm.
  These checks stop an agent from approving by accident; they are not a security boundary
  (anyone with the repo can edit files); the owner's merge review is the last check.

  -ExtraRound runs ONE AI round past the limit (a 4th), only when the owner decided so for
  this branch and the decision is logged in reviews/<branch>.md as a line of this form
  (committed with the branch, so the PR shows it):

    **Extra round (owner decision 2026-12-12):** round 4 of fix/backend-x, reviewer gemini - <why>

  The round number must be the next one, the branch this branch, exactly 3 AI rounds must
  have run, and -Reviewer must name the reviewer of the entry. A second extra round is
  refused. Like -OwnerApprove this is a record, not a security boundary: the owner reads
  the entry in the PR.

.EXAMPLE
  powershell -File scripts/review.ps1
  powershell -File scripts/review.ps1 -ExtraRound -Reviewer gemini
  powershell -File scripts/review.ps1 -Reviewer codex
  .\scripts\review.ps1 -OwnerApprove -Reason "tests only: it.each rewrite, no production code"
#>
param(
    [ValidateSet("auto", "coderabbit", "opencode", "gemini", "groq", "claude", "codex")]
    [string]$Reviewer = "auto",
    [string]$Base = "",    # default: origin/main (what the pre-push gate compares with), else main
    [switch]$Gate,         # called by the pre-push gate
    [switch]$OwnerApprove, # owner approval round instead of a review (see .DESCRIPTION)
    [switch]$ExtraRound,   # one AI round past the limit, by a logged owner decision (see .DESCRIPTION)
    [switch]$ShowChain,    # print the reviewer chain for this branch and exit
    [string]$Reason = ""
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
if (-not $ShowChain -and (git status --porcelain -- . ":(exclude)reviews")) {
    Fail "commit your changes first: the reviewer reads committed history ($Base...HEAD)."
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
$ownerRounds = ([regex]::Matches($sections, "(?m)^_Reviewer: owner\b")).Count

function Write-ReviewFile([string]$section, [string]$extraHeader) {
    # Appends a round and rewrites the header (who reviewed each round).
    $all = if ($sections) { "$sections`n`n$section" } else { $section }
    $who = [regex]::Matches($all, "(?m)^## Round (\d+)\s*\n\s*\n_Reviewer: (\S+) \(([^;)]*)") |
        ForEach-Object { "round $($_.Groups[1].Value): $($_.Groups[2].Value) ($($_.Groups[3].Value))" }
    $header = "# Review: $branch`n`n**Reviewed by:** $($who -join '; ')  `n**Checklist:** docs/REVIEW_CHECKLIST.md"
    if ($extraHeader) { $header += "  `n$extraHeader" }
    [IO.File]::WriteAllText($reviewFile, "$header`n`n$all`n", $utf8)
}

# --- owner approval ------------------------------------------------------------------------------
if ($OwnerApprove) {
    if ($Gate) { Fail "-OwnerApprove cannot run from the pre-push gate." }
    # Coding agents run commands without a console: no interactive session, redirected streams,
    # and (Claude Code) CLAUDECODE=1 in the environment. Refuse all of them.
    $agentVars = @("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "OPENCODE", "CODEX_SANDBOX")
    $agent = @($agentVars | Where-Object { [Environment]::GetEnvironmentVariable($_) })
    if (-not [Environment]::UserInteractive -or [Console]::IsInputRedirected -or
            [Console]::IsOutputRedirected -or $agent.Count) {
        Fail ("-OwnerApprove is for the owner, typed in an interactive terminal (not a script or a coding agent)." +
              $(if ($agent.Count) { " Agent session detected: $($agent -join ', ')." } else { "" }))
    }
    $why = ($Reason -replace "[\r\n]+", " ").Trim()
    if ($why.Length -lt 10) { Fail "give the reason for the approval: -Reason `"<at least 10 characters>`"." }
    $name = (git config user.name | Out-String).Trim()
    $email = (git config user.email | Out-String).Trim()
    if (-not $name -or -not $email) { Fail "set git user.name and user.email first (they sign the approval)." }
    $head = (git rev-parse --short=12 HEAD).Trim()
    # The commits this approval covers: after the last round (or main) up to HEAD, without
    # main's own commits (a merge of main brings those in). Same reviewer-line pattern as the
    # gate (REVIEWER_RE), which tolerates a line split by a stray CR.
    $from = $Base
    $prev = [regex]::Matches($sections, "(?m)^_Reviewer: \S+(?:[^\n]|\n(?!\s*\n))*? - \S+?\.\.\.([0-9a-f]{7,40}) on ")
    if ($prev.Count) {
        $last = $prev[$prev.Count - 1].Groups[1].Value
        cmd /c "git merge-base --is-ancestor $last HEAD >NUL 2>&1"
        if ($LASTEXITCODE -eq 0) { $from = $last }
    }
    $commits = @(git log --format="%h %s" "$from..HEAD" "^$Base" -- . ":(exclude)reviews")
    if (-not $commits.Count) { Fail "nothing to approve: no code commit after $from." }
    # What the approval overrides: the last round's blocker/major findings.
    $lastRound = if ($sections) { ($sections -split "(?m)^(?=## Round \d+)")[-1] } else { "" }
    $blocking = @($lastRound -split "\r?\n" | Where-Object { $_ -match "(?i)\[\s*(blocker|major)\s*\]" })
    Write-Host ""
    Write-Host "OWNER APPROVAL for $branch (not an AI review), signed by $name <$email>"
    Write-Host "Reason: $why"
    Write-Host "AI rounds used: $($total - $codexRounds - $ownerRounds) of 3 (+ $codexRounds Codex, $ownerRounds owner)"
    if ($blocking.Count) {
        Write-Host "The last round has blocker/major findings that this approval overrides:" -ForegroundColor Yellow
        $blocking | ForEach-Object { Write-Host "  $($_.Trim())" -ForegroundColor Yellow }
    }
    Write-Host "Commits ($from..$head):"
    $commits | ForEach-Object { Write-Host "  $_" }
    $typed = Read-Host "Type the branch name ($branch) to approve these commits"
    if ($typed -ne $branch) { Fail "not confirmed (you typed '$typed'); nothing was recorded." }
    $round = $total + 1
    $stamp = (Get-Date).ToString("yyyy-MM-dd HH:mm")
    $signer = (("$name <$email>" -replace "[();]", "") -replace " - ", " / ") -replace "\s+", " "
    $list = ($commits | ForEach-Object { "- $_" }) -join "`n"
    $section = "## Round $round`n`n_Reviewer: owner ($signer; owner approval, not an AI review) - $Base...$head on $stamp._`n`n" +
               "### Verdict`nowner approval`n`n### Reason`n$why`n`n### Approved commits`n$list`n`n### Findings`nNone."
    Write-ReviewFile $section "**Round ${round}:** owner approval by $signer (not an AI review)"
    Write-Host "Saved $reviewFile (round $round, owner approval). Commit it, then push."
    exit 0
}

# --- settings: process env first, then REVIEW_* keys from .env (no other key is read) ----------
$dotenv = @{}
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
    foreach ($line in [IO.File]::ReadAllLines($envFile, $utf8)) {
        if ($line -match '^\s*(REVIEW_[A-Z_]+|GROQ_REVIEW_MODEL)\s*=\s*(.*?)\s*$') { $dotenv[$Matches[1]] = $Matches[2].Trim('"', "'") }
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
$groqModel = Setting "GROQ_REVIEW_MODEL" "openai/gpt-oss-120b"
$coderabbitMin = [int](Setting "REVIEW_CODERABBIT_TIMEOUT_MIN" "30")
$isWeb = $branch -match '^(feat|fix)/web-'

function Normalize-Spec([string]$spec) {
    if ($spec -eq "claude") { return "claude/$claudeModel" }
    if ($spec -eq "gemini") { return "gemini/$geminiModel" }
    if ($spec -eq "groq") { return "groq/$groqModel" }
    if ($spec -eq "coderabbit") { return "coderabbit-cli" }
    return $spec
}
# The same chain for both sides: the CodeRabbit CLI, free opencode models, then Gemini, then
# Groq, then claude -p.
$side = if ($isWeb) { "WEB" } else { "BACKEND" }
$author = Setting "REVIEW_AUTHOR_MODEL_$side" "claude-opus-5-5"
$chain = @("coderabbit-cli", (Setting "REVIEW_MODEL_$side" "opencode/deepseek-v4.1-flash-free"),
           (Setting "REVIEW_MODEL_${side}_FALLBACK" "opencode/mimo-v2.6-flash-free"),
           "gemini", "groq", "claude")
function Model-Of([string]$spec) { return ($spec -split "/")[-1] }
# Any Claude model, however the id is written: claude/..., anthropic/claude-..., a Bedrock id
# (us.anthropic.claude-...), or a bare family name (opus, sonnet, haiku, fable, mythos).
function Is-Claude([string]$spec) {
    return $spec -match '(?i)claude|anthropic|(^|[/._:\s-])(opus|sonnet|haiku|fable|mythos)([/._:\s-]|$)'
}
function Is-Author([string]$spec) { return [bool]$author -and ((Model-Of $spec) -eq (Model-Of $author)) }
# Code written by a Claude model is never reviewed by a Claude model (claude -p, or a Claude
# model behind opencode), whatever REVIEW_MODEL_* says.
$authorIsClaude = Is-Claude $author
$chain = @($chain | ForEach-Object { Normalize-Spec $_ } | Select-Object -Unique)
if ($authorIsClaude) { $chain = @($chain | Where-Object { -not (Is-Claude $_) }) }
if ($Reviewer -ne "auto") {
    if ($Reviewer -eq "claude" -and $authorIsClaude) {
        Fail "-Reviewer claude: this branch is written by a Claude model ($author), so its reviewer is not Claude. Use opencode or gemini."
    }
    $pick = @($chain | Where-Object { $_ -like "$Reviewer*" } | Select-Object -First 1)
    if (-not $pick.Count -and $Reviewer -eq "opencode") {
        Fail "-Reviewer opencode: no opencode model is left in this branch's chain (check REVIEW_MODEL_* in .env)."
    }
    $chain = if ($pick.Count) { $pick } elseif ($Reviewer -eq "codex") { @("codex") } else { @(Normalize-Spec $Reviewer) }
    if ($authorIsClaude -and @($chain | Where-Object { Is-Claude $_ }).Count) { Fail "-Reviewer ${Reviewer}: a Claude model cannot review this branch." }
}
if (-not $chain.Count) { Fail "no reviewer is left for this branch (check REVIEW_* in .env)." }
# Specs go into a cmd line: allow only model-id characters.
foreach ($spec in $chain) {
    if ($spec -notmatch '^[A-Za-z0-9._:/-]+$') { Fail "reviewer model '$spec' has characters a model id cannot have (check REVIEW_* in .env)." }
}
if ($ShowChain) {
    $shown = @($chain | Where-Object { -not (Is-Author $_) })
    $shown | ForEach-Object { Write-Output $_ }
    if ($shown.Count) { exit 0 } else { exit 1 }
}

if ($Reviewer -eq "codex") {
    if ($codexRounds -ge 3) { Fail "Codex already ran 3 rounds on this branch." }
} elseif ($ExtraRound) {
    # One round past the limit, by the owner's logged decision for this branch (.DESCRIPTION).
    $aiRounds = $total - $codexRounds - $ownerRounds
    $entry = [regex]::Match($sections, "(?m)^\*\*Extra round \(owner decision (\d{4}-\d{2}-\d{2})\):\*\* round (\d+) of (\S+), reviewer ([a-z]+) - \S")
    if (-not $entry.Success) { Fail "-ExtraRound: reviews/<branch>.md has no '**Extra round (owner decision YYYY-MM-DD):** round N of <branch>, reviewer <name> - <why>' line." }
    if ($aiRounds -ne 3) { Fail "-ExtraRound is for exactly one round after 3 AI rounds; this branch has $aiRounds." }
    if ([int]$entry.Groups[2].Value -ne $total + 1) { Fail "-ExtraRound: the owner's entry is for round $($entry.Groups[2].Value), the next round is $($total + 1)." }
    if ($entry.Groups[3].Value -ne $branch) { Fail "-ExtraRound: the owner's entry is for branch $($entry.Groups[3].Value), not $branch." }
    if ($Reviewer -ne $entry.Groups[4].Value) { Fail "-ExtraRound: the owner's entry names reviewer $($entry.Groups[4].Value); run with -Reviewer $($entry.Groups[4].Value)." }
    Write-Host "EXTRA ROUND $($total + 1) for $branch by owner decision of $($entry.Groups[1].Value) (reviewer: $Reviewer)" -ForegroundColor Yellow
} elseif ($total - $codexRounds - $ownerRounds -ge 3) {
    Fail ("round limit reached (3 AI rounds). List what is left under 'Remaining review findings' in the PR, and ask the owner about any blocker/major. " +
          "The owner can approve the remaining commits: .\scripts\review.ps1 -OwnerApprove -Reason `"<why>`".")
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

function Run-Watched([string]$cmdLine, [string]$watchFile, [string]$loginPattern = $noLogin, [int]$limitSec = 0) {
    # Runs cmd /c <cmdLine> with a timeout. Some CLIs (opencode) only log a usage limit and then
    # keep retrying, so the log is watched and the process killed as soon as a limit or login
    # prompt shows up. Returns @{ status = ok|limit|login|timeout|error; code = exit code }.
    $psi = New-Object Diagnostics.ProcessStartInfo "cmd.exe", "/d /s /c `"$cmdLine`""
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    # The repo root, whatever directory the script was called from: the reviewers read the
    # repo from their working directory (opencode 2.x has no --dir; Set-Location alone does
    # not move a .NET child process).
    $psi.WorkingDirectory = $root
    $p = [Diagnostics.Process]::Start($psi)
    $deadline = (Get-Date).AddSeconds($(if ($limitSec -gt 0) { $limitSec } else { $timeoutSec }))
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
    # gemini and groq only receive text.
    Remove-Item $outFile, $logFile -ErrorAction SilentlyContinue
    if ($spec -eq "codex") {
        if (-not (Get-Command codex -ErrorAction SilentlyContinue)) { return @{ status = "error"; detail = "Codex CLI not installed" } }
        $r = Run-Watched "codex exec --sandbox read-only -c approval_policy=never --ephemeral --color never -C `"$root`" -o `"$outFile`" - < `"$promptFile`" > `"$logFile`" 2>&1" $logFile $loginPattern
    } elseif ($spec -like "claude/*") {
        if (-not (Get-Command claude -ErrorAction SilentlyContinue)) { return @{ status = "error"; detail = "Claude Code CLI not installed" } }
        $model = $spec.Substring(7)
        # No shell: the diff is in the prompt. Read rules also cover Grep and Glob; .env and .playwright-mcp/
        # (secrets.env, screenshots) at any depth are denied so an injected instruction cannot copy secrets.
        $deny = "Read(./.env) Read(./.env.*) Read(**/.env) Read(**/.env.*) Read(//**/.env) Read(//**/.env.*) Read(./.playwright-mcp/**) Read(**/.playwright-mcp/**) Read(//**/.playwright-mcp/**) Read(**/*.pem) Read(**/*.key) Read(**/*.p12) Read(**/*.pfx) Read(//**/*.pem) Read(//**/*.key) Read(//**/*.p12) Read(//**/*.pfx) Read(**/*id_rsa*) Read(**/*id_ed25519*) Read(//**/*id_rsa*) Read(//**/*id_ed25519*) Read(**/*id_ecdsa*) Read(**/*id_dsa*) Read(//**/*id_ecdsa*) Read(//**/*id_dsa*)"
        $denyArgs = ($deny -split " " | ForEach-Object { "`"$_`"" }) -join " "
        $r = Run-Watched "claude -p --model $model --no-session-persistence --tools Read,Grep,Glob --allowedTools Read,Grep,Glob --disallowedTools $denyArgs < `"$inlineFile`" > `"$outFile`" 2> `"$logFile`"" $logFile
    } elseif ($spec -eq "coderabbit-cli") {
        # The CLI's own sign-in (the owner's); 3 limit, 4 not installed, 5 not signed in,
        # 6 its timeout, 7 incomplete (skipped files or review). Never a pass.
        $r = Run-Watched "`"$python`" `"$root/scripts/review_coderabbit.py`" --base $Base --timeout-min $coderabbitMin --out `"$outFile`" 2> `"$logFile`"" $logFile $noLogin (($coderabbitMin * 60) + 120)
        $why = ((Read-Shared $logFile) -split "\r?\n" | Where-Object { $_ -match "\S" } | Select-Object -Last 1)
        switch ($r.code) {
            3 { $r.status = "limit" }
            4 { return @{ status = "error"; detail = "CodeRabbit CLI not installed" } }
            5 { return @{ status = "error"; detail = "unavailable: CodeRabbit CLI not signed in (the owner signs in)" } }
            6 { return @{ status = "timeout"; detail = (One-Line "unavailable: $why") } }
            7 { return @{ status = "error"; detail = (One-Line "unavailable: $why") } }
        }
    } elseif ($spec -like "gemini/*") {
        $model = $spec.Substring(7)
        $r = Run-Watched "`"$python`" `"$root/scripts/review_gemini.py`" --prompt `"$promptFile`" --diff `"$diffFile`" --model $model --out `"$outFile`" 2> `"$logFile`"" $logFile
        if ($r.code -eq 4) { return @{ status = "error"; detail = "GEMINI_API_KEY not set" } }
        if ($r.code -eq 3) { $r.status = "limit" }
    } elseif ($spec -like "groq/*") {
        $model = $spec.Substring(5)
        $r = Run-Watched "`"$python`" `"$root/scripts/review_groq.py`" --prompt `"$promptFile`" --diff `"$diffFile`" --model $model --out `"$outFile`" 2> `"$logFile`"" $logFile
        if ($r.code -eq 4) { return @{ status = "error"; detail = "GROQ_API_KEY not set" } }
        if ($r.code -eq 3) { $r.status = "limit" }
    } else {
        if (-not (Get-Command opencode -ErrorAction SilentlyContinue)) { return @{ status = "error"; detail = "opencode CLI not installed" } }
        $msg = "Review this change. Follow the instructions in the attached review-prompt.md; the attached change-under-review.diff is the change under review."
        $r = Run-Watched "opencode run `"$msg`" -m $spec --agent reviewer --print-logs --log-level warn -f `"$promptFile`" -f `"$diffFile`" < NUL > `"$outFile`" 2> `"$logFile`"" $logFile $loginPattern
    }
    if ($r.status -ne "ok") {
        $detail = switch ($r.status) {
            "limit"   { "usage/rate limit reached" }
            "login"   { "asks for an interactive login" }
            "timeout" { if ($spec -eq "coderabbit-cli") { "no answer within $coderabbitMin min" } else { "no answer within $timeoutSec s" } }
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

# --- run the chain -------------------------------------------------------------------------------
$attempts = New-Object System.Collections.Generic.List[string]
$used = $null
$body = $null
$treeBefore = (git status --porcelain --untracked-files=all | Out-String)
try {
    foreach ($spec in $chain) {
        if (Is-Author $spec) {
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
# Header: who reviewed each round, and why the latest round moved down the chain.
$moved = if ($attempts.Count) { "**Round $round moved to ${used}:** $($attempts -join '; ')" } else { "" }
Write-ReviewFile $section $moved
Write-Host "Saved $reviewFile (round $round, reviewer: $used). Commit it with the branch."
