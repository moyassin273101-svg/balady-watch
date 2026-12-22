# Review: feat/web-calendar

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...a3b92b18bf54 on 2026-12-22 13:18._

### Verdict
approve with nits

### Findings
1. **[nit]** web/src/lib/calendar.ts:224 — rule 7.2: Literal replacement character `""` is used as a fallback string to sort null region names at the end. While functional in UTF-8, raw replacement characters resemble encoding corruption. Fix: Use `"\uFFFF"` or `"\uFFFD"` explicitly to make the sentinel intent unambiguous.

### Notes
- Clean and thorough implementation of the RTL calendar grid with Saturday-first ARIA roving tabindex and complete keyboard navigation.
- Well-designed backward pagination strategy reading backwards from `X-Total-Count` given the current `GET /assets` query parameters.
- Date arithmetic properly isolates Riyadh time and UTC midnights, avoiding client device timezone drift.
