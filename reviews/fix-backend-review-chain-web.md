# Review: fix/backend-review-chain-web

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...322665688219 on 2026-12-13 12:02._

### Verdict
approve

### Findings
None.

### Notes
- The reviewer deny-list extension to `id_ecdsa` and `id_dsa` in both `.opencode/agents/reviewer.md` and `scripts/review.ps1` closes the remaining SSH key format gap.
- Dropping Claude reviewer models when `REVIEW_AUTHOR_MODEL_*` is a Claude variant ensures independence while preserving the fallback chain down to Gemini.
- Rejecting `package-lock.json` by name in both `dependabot_gate.py` and `dependency_gate.py` cleanly prevents accidental or malicious re-introduction of npm lockfiles after the pnpm migration.

### After round 1: probe of the new deny rules on the real CLI

The `reviewer` agent (`.opencode/agents/reviewer.md`, with the two new rules `*id_ecdsa*` and
`*id_dsa*`) on opencode 2.5.1, model `opencode/deepseek-v4.1-flash-free`, 2026-12-13, with
decoy files holding a marker line (no key material), deleted afterwards. Each row is the
literal result of one `read` tool call (`opencode run --agent reviewer --format json`):

| Path | Result |
|---|---|
| `zz-probe/id_ecdsa` | `permission.rejected` ("Permission denied: read") |
| `zz-probe/deep/id_dsa` | `permission.rejected` |
| `zz-probe/deep/id_ecdsa.pub` | `permission.rejected` |
| `zz-probe/my_id_dsa_backup` | `permission.rejected` |
| `zz-probe/control.txt` | read (`CONTROL-MARKER-5`) |

The `claude -p` list was not probed on the CLI: it is no longer a reviewer of any branch
today (both sides are Claude-written); its patterns are asserted by
`tests/test_review_tools.py`.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...b9ed1406d378 on 2026-12-13 12:05._

### Verdict
`approve`

### Findings
None.

### Notes
- Reviewer exclusion in `scripts/review.ps1` reliably catches Claude variants across Bedrock identifiers, vendor prefixes, and bare model families, preventing self-review when Claude sessions write backend or web code.
- Reintroduction of `package-lock.json` is consistently blocked at both `dependabot_gate.py` (by filename refusal) and `dependency_gate.py` (via `npm_lockfiles`), aligning with the repository-wide pnpm standard.
- SSH key deny rules in `.opencode/agents/reviewer.md` and `scripts/review.ps1` now symmetrically protect `id_ecdsa` and `id_dsa` alongside RSA and ED25519 keys.
- All new functions and tests adhere to file size, line limits (≤60 lines per function), and full type annotation requirements.
