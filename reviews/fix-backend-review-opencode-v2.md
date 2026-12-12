# Review: fix/backend-review-opencode-v2

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/mimo-v2.6-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...ddceba28a96f on 2026-12-12 17:50._

### Verdict
`approve with nits`

### Findings
1. **[minor]** scripts/review.ps1:264,321 — rule 8.1: this is a bug fix in the reviewer chain (the opencode step could not have run at all: `--dir` is not a `run` flag in opencode 2.x, and `WARN` is not one of the `--log-level` choices), and nothing guards against it regressing. The script is only covered by cheap text assertions already (`tests/test_review_tools.py:120` ascii check, `:128` owner-round format), so the two defects that silently pushed every backend review to Gemini/Claude stay undetectable if someone re-adds `--dir` or an uppercase level. Fix: add one assertion in `tests/test_review_tools.py`, in the style of `test_owner_round_format_matches_the_gate_tests`, that the opencode line in `scripts/review.ps1` contains `--log-level warn`, contains no `--dir`, and that `Run-Watched` sets `$psi.WorkingDirectory`.

### Notes
- Checked the two claims against the current opencode CLI docs (Context7, `/anomalyco/opencode`): `opencode run` takes `-m/--model`, `--agent`, `-f/--file` and no `--dir` (the directory is a positional argument on the root command), and the global `--log-level` choices are lowercase (`all|trace|debug|info|warn|warning|error|fatal|none`), strictly matched. Both changes match the 2.x CLI; `--print-logs` is still a valid global flag.
- Scope of the `WorkingDirectory` change is broader than opencode: it now also applies to `codex exec` (which already passes `-C "$root"`), `claude -p` and the Gemini helper. All four command lines use absolute paths (`$promptFile`, `$diffFile`, `$outFile`, `$logFile`, `$root/scripts/...`), so none of them break; it also pins the `claude -p` `Read(./.env)` deny patterns and `.opencode/agents/reviewer.md` read globs to the repo root, which is the right behaviour.
- Worth confirming that the watcher still sees what it scans for: per the docs, `--print-logs` prints client logs, while "server logs require `--standalone`". If opencode 2.x reports a provider 429/login only server-side, `Run-Watched` will not match `$limitPattern`/`$loginPattern` mid-run and a stuck reviewer can only be caught by the 900 s `REVIEW_TIMEOUT_SEC` (the post-exit checks at `review.ps1:277-278` still classify the failure, so it fails safe, just slowly).
- The comment at `review.ps1:261-263` says the root is used "whatever directory the script was called from", but that guarantee is stated for the reviewer process only; the diff the reviewer receives is built by a native `git` child at `review.ps1:218` with the pathspec `.`. Quick sanity run from a subdirectory (`cd web; powershell -File ../scripts/review.ps1`) would confirm the reviewer gets the whole-repo diff, not a `web/`-scoped one.
- With the primary backend reviewer (opencode/deepseek) actually running for the first time, expect rounds whose headers no longer say "moved on"; when the reviewer summaries are committed, old rounds that record an opencode failure keep their own text, so nothing there needs rewriting.

## Round 2

_Reviewer: opencode (opencode/mimo-v2.6-flash-free) - origin/main...fba16abeaedf on 2026-12-12 18:12._

### Verdict
`changes requested`

### Findings
1. **[major]** .opencode/agents/reviewer.md:18 — rule 3.2: the secret denials cover only the `read` action, while `grep` (allowed on `*` at line 18, after the deny-all) and `glob` stay allowed for every path. By the file's own documented semantics ("the last match wins"), `grep` against `.env` or `.playwright-mcp/secrets.env` matches only the deny-all and `grep * allow` → allowed, and grep output contains file content lines — so secrets can still reach the external reviewer model, which is exactly what the comment at lines 4–7 and 21 claims is prevented (the claude reviewer's deny list at scripts/review.ps1:308-310 covers Grep/Glob too; this config does not). Fix: add `grep` (and `glob` for `*.playwright-mcp/*`) deny rules for `*.env`, `*.env.*` and `*.playwright-mcp/*` *after* the allow rules; if opencode applies read rules to grep/glob automatically, document that in the file instead. Extend `test_the_opencode_reviewer_agent_denies_everything_but_reading` (tests/test_review_tools.py:165) to assert no allow rule covers grep/glob on those resources — today it only checks that the allow *set* is {read, glob, grep} and would pass with this bypass in place.
2. **[minor]** .opencode/agents/reviewer.md:8 — rule 8.1: the new `permissions:` frontmatter has never been executed against opencode: the only recorded round (reviews/fix-backend-review-opencode-v2.md:8) ran at `ddceba2`, before fba16ab replaced the 1.x `permission:` block, and the new test at tests/test_review_tools.py:165 only greps the markdown text, so it cannot fail if opencode rejects or silently ignores the key (an ignored deny-all fails open — round 1 completed under a config 2.x may not have read). Fix: run the next round (`powershell -File scripts/review.ps1`, required by the gate anyway) and confirm from `--print-logs` that the agent loads the rules with no permission warnings/errors; cite the Context7 lookup of the 2.x agent-frontmatter schema in the PR's MCP verification.
3. **[minor]** .opencode/agents/reviewer.md:23 — rule 3.2: `resource: "*.env"` / `"*.env.*"` only match if `*` spans `/`; a nested `web/.env` (or any `.env` below the root) would match `read * allow` with no later deny. The claude deny list (scripts/review.ps1:310) deliberately covers `**/.env` at every depth, so depth matters in this repo's threat model. Fix: confirm opencode's resource matching and use `**/.env`-style patterns if `*` is single-segment; add a nested-path case to the test.

### Notes
- Round 1 covered only `origin/main...ddceba2`; `4dbba9d` and `fba16ab` are code commits after the reviewed one, so the pre-push gate will require round 2 before this branch can be pushed — run the review and commit the updated `reviews/fix-backend-review-opencode-v2.md`.
- Round 1's only finding (a regression test for `--dir`/`--log-level`) is properly addressed by `test_the_opencode_reviewer_is_called_the_way_opencode_2_accepts` (tests/test_review_tools.py:137); the `--dir` removal and lowercase `--log-level warn` match the opencode 2.x CLI per round 1's Context7 check.
- `$psi.WorkingDirectory = $root` (scripts/review.ps1:264) also applies to the claude, codex and gemini reviewers; all their command paths are absolute and codex already passes `-C "$root"`, so nothing breaks.
- File sizes, function lengths, type hints, English-only comments and conventional commit prefixes are all within the rules; no secrets or `.env` content appear in the diff.
- I was not given the PR description, so checklist §9 (the "MCP verification" section, including the opencode docs lookup behind fba16ab) could not be verified here.
