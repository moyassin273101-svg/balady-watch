# Review: chore/review-groq

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...67b98b71a84b on 2026-12-21 16:42._

### Verdict
approve

### Findings
None.

### Notes
- Adding Groq to `scripts/review.ps1` provides an independent fallback behind Gemini while respecting the author-model isolation rule (never reviewing Claude-written code with a Claude model).
- Chunking the diff under the TPM limit via `scripts/review_chunks.py` and honoring `x-ratelimit-*` headers allows the free tier to be used reliably without truncating diff context.
- `scripts/review_gate.py` modified lines without increasing total line count, maintaining compliance with the oversized file growth rule.
