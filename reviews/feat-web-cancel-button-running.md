# Review: feat/web-cancel-button-running

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to opencode/deepseek-v4.1-flash-free:** coderabbit-cli: usage/rate limit reached

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free; after coderabbit-cli: usage/rate limit reached) - origin/main...5e9304b56505 on 2026-12-28 16:14._

### Verdict
`changes requested`

### Findings
1. **[major]** `web/src/components/robot/robot-run-card.tsx:99` (with `web/src/lib/robot-cancel.ts:32`, `web/src/lib/robot-session.ts:34`, `web/src/components/robot/cancel-run-dialog.tsx:8`, `docs/features/robot-console.md:206`) — rule 1.1: the card now offers «إلغاء التشغيل» for a `running` run, and the confirm dialog and the new doc paragraph promise «إذا كان الروبوت يعمل الآن فسيُطلب إيقافه خلال لحظات» / "a stop is asked of it within moments (with the device's next heartbeat)". That `stop_run` signal exists only for a run a robot console holds (`app/services/robot_console.py:183-189` filters `RobotRun.console_id == console.id`). A run launched from a browser tab («تشغيل على جهازي», `web/src/lib/robot-launch.ts:21`) has `console_id = None`, so no stop is ever sent: after the cancel the run is `cancelled`, the account is released for the next run, the tab's heartbeats just stop (`robot-session.ts:34` → `stopRobotSession`), and the UiPath process started via `startWithRobotJs` keeps running and can still submit on the portal (`stopCurrentProcess` is never called outside the console page). The user-facing promise of the dialog is therefore false for the attended browser flow, which this diff now exposes. Fix: on cancelling (and on the heartbeat's `"stopped"` answer) a run this tab launched, keep the process name/stop handle in the session and stop it through `stopCurrentProcess`; and word the dialog and `docs/features/robot-console.md` so they only promise a stop the platform actually sends (or state the limit for browser-launched runs).
2. **[major]** `docs/features/case-detail.md:131` — rule 10.2: the handoff file now contradicts the diff. §8 (lines 178-181) was updated, but §5 "What each role sees" still says `licensing_manager` and `admin` get "no" robot buttons (lines 129-130), that the robot buttons follow "the permissions of `GET /me` and the task's `can_run_robot`" (lines 121-123), and that the operator sees «إلغاء التشغيل» only "when it is `queued` or `ready`" (line 131). The new code (`runCardActions`, cancelling a `running` run, `can_cancel` for `robots:cancel_any`) makes all three wrong; the "Checked against `web/src` on 2026-12-13" dates (lines 6 and 79) are stale too. Fix: update the §5 role table and the sentence at lines 121-123 (a `licensing_manager` row with «إلغاء التشغيل» only; operator cancel for queued, ready or running, from the run's `can_cancel`) and the two dates.
3. **[nit]** `web/src/lib/robot-cancel.ts:28` — rule 7.1: `run: { status: string; can_cancel: boolean }` widens `status` to any string, so a typo in a caller or a new run status is not checked; the card always passes a `RobotRunDetail`. Fix: `Pick<RobotRunDetail, "status" | "can_cancel">` (or `RobotRunStatus`), keeping the `=== true` guard for the missing-field case the test covers.

### Notes
- The core change matches the contract: `RobotRunDetail.can_cancel` is a required boolean (`web/src/types/api.d.ts:4023`, `api/schemas_robots.py:64`) and the backend already allows cancelling a queued, ready or running run (`api/robots.py:111-121`, `app/services/robot_views.py:114`), so no API change and no `openapi.json`/generated-output work is needed.
- `runCardActions` keeps the launch rule identical to the old inline check (`status === "ready" && !launchedHere && canRun`); the new tests cover the status/permission matrix and the missing-field fallback.
- Pre-existing and untouched by this diff, worth a separate cleanup: `docs/features/robot-console.md:79` says "the page does not read `stop_run` yet" while lines 131-147 (and `robot-console-stop.test.ts`) describe the page acting on it.
- File sizes are fine: `robot-run-card.tsx` 145 lines, `RobotRunActions` 50 lines, `robot-cancel.ts` 33, the test 79.
- The web-only change plus `web/`'s sections of the two feature docs stays within the frontend ownership area in `AGENTS.md`.
