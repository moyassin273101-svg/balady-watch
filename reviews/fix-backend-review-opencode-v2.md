# Review: fix/backend-review-opencode-v2

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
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
