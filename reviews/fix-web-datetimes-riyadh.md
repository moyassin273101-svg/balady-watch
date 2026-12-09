# Review: fix/web-datetimes-riyadh

**Reviewed by:** round 1: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...777253ee79f8 on 2026-12-09 17:22._

### Verdict
owner approval

### Reason
Gemini 503 + opencode timeout; owner reviewed 1bb1122..777253e (UTC parse of offset-less datetimes, Riyadh display, date-only no shift, fraction cut to ms, new Date guard)

### Approved commits
- 777253e fix(web): cut API fractional seconds to milliseconds before parsing
- 3657030 fix(web): normalize z and +HHMM offsets before parsing
- 5e251d7 test(web): refuse new Date(value) outside lib/datetime.ts
- 1bb1122 fix(web): read API datetimes as UTC and show them in Riyadh time

### Findings
None.
