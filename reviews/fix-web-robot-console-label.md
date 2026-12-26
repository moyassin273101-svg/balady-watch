# Review: fix/web-robot-console-label

**Reviewed by:** round 1: groq (groq/openai/gpt-oss-120b)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to groq/openai/gpt-oss-120b:** coderabbit-cli: exited with code 1: coderabbit error: Review failed: Reviews are not available on this organization's usage-based plan right now. | Previous local review has no stored findings.; opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached; gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

## Round 1

_Reviewer: groq (groq/openai/gpt-oss-120b; after coderabbit-cli: exited with code 1: coderabbit error: Review failed: Reviews are not available on this organization's usage-based plan right now. | Previous local review has no stored findings., opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...a2f93454d224 on 2026-12-26 19:52._

### Verdict
approve

### Findings
None.

### Notes
- Reviewed in 1 part(s) of the diff (Groq token limit); every part was reviewed.
- Consider adding the same `robot_console` key to other language files for consistency.
- Verify that the backend role identifier `robot_console` is already defined; otherwise add it to the role enum.
- No further changes needed for this PR.
