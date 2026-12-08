# Review: fix/backend-demo-hardening

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached; gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...9ddb3e3d0630 on 2026-12-08 19:55._

### Verdict
approve with nits

### Findings
1. **[minor]** app/services/storage.py:107 (`get_storage()`, called from app/services/documents.py:71, app/services/robots.py:495 and :519, and app/services/robot_views.py:125) — rule: API errors are Arabic `detail`, and the unhandled-failure path must be clean. `StorageConfigError` is new and has an Arabic message, but nothing outside `storage.py` references it (confirmed by grep). An upload, robot file callback or screenshot URL with incomplete S3 settings therefore ends as a bare 500 or a raw exception, and the Arabic text never reaches the user. Fail-closed is correct, but it should fail with a clear response. Fix: map `StorageConfigError` to a 503 with the Arabic `detail` in `api/` (an exception handler or in `documents.upload`'s caller). In the robot callbacks, record a failure instead of crashing the run. Add a test for the upload endpoint with S3 unset.

2. **[minor]** app/services/renewal.py:52 — rule: audit and data integrity for alerts. The `DELETE` removes every alert of the asset, not only expiry alerts. `Alert` has no kind column, and `checks.py:54-57` appends dependency warnings ("⚠ …") to the same message. A dependency warning that is still true (for example, Civil Defense expiring before the new Balady date) is deleted together with the old expiry alert. The alert history is also hard-deleted. `alerts_cleared` in the audit row records only the count, not what was removed. Fix: either record the deleted alert messages or ids in the audit `before`, or mark them superseded instead of deleting. At minimum, state in DECISIONS.md that dependency warnings are cleared too and that `run_checks` re-raises them on its next run.

3. **[nit]** app/services/storage.py:60 — `BOTOCORE_DEFAUT_SESSION_VARIABLES` is a private botocore constant (the typo is botocore's own). A botocore upgrade can break it at import time of the first S3 use, and the process would fail at runtime. `test_the_client_uses_only_the_s3_settings` does catch this in CI. Fix: pin or bound the botocore version in `pyproject.toml`, and add a comment that the test guards this private import.

4. **[nit]** app/services/demo.py:62 — `_is_local` trusts the hostname only. `localhost` or `127.0.0.1` can be an SSH tunnel or port-forward to a real database, so the local check can pass for a remote server. The `--yes` flag and the printed target are the remaining guards. Fix: none required; note the limit in the docstring or DECISIONS.md.

### Notes
- Moving `DemoError` out of `demo_driver` and into `demo.py` is clean. A grep found no leftover importers. The single `refuse_production()` removes the duplication flagged in the earlier review.
- The new tests cover the fail-closed S3 paths, the remote-database refusal without `APP_ENV`, password hiding and the `--yes` flow. File sizes should be rechecked: `storage.py` grows to about 110 lines, which is under the limit.
- `.env.example` documents `S3_ALLOW_AWS`. `scripts/smoke_infra.py` builds its own boto3 client from `S3_*` explicitly and is unaffected.
