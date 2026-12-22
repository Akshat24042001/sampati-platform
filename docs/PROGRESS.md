# Progress

## Current phase
Phase 2 gate passed (P2-13, tag `phase-2`; reviewer PASS on 19 December 2026 after the fixes below). Phase 1 gate passed (tag `phase-1`). P1-14 stays [~] (recorder part needs the recorder login).

## Gate review findings fixed (18 to 19 December 2026)
1. Token in logs: uvicorn's access log is dropped (filter in `configure_logging`) and every uvicorn command has `--no-access-log` (README, Playwright). Test `test_log_secrets.py`.
2. Stale Today screen: zone states and problems refetch every 10 s (`REFETCH_SECONDS`, same as `VISION_HEARTBEAT_SECONDS`). Vitest "refresh".
3. Zone trust: only the zone's owner camera (lowest camera id, as vision) counts (`zones.owner_camera_id`). Tests `test_zone_trusts_only_its_owner_camera` and its pair.
4. Day start is midnight in the site's time zone, times still UTC. Test `test_day_starts_at_midnight_in_the_site_time_zone`.
5. Login row is locked (`FOR UPDATE`), so parallel wrong passwords cannot beat the lockout. Test `test_parallel_wrong_logins_still_lock_the_account`.
6. `/api/v1/live` needs `incidents.view`. Test `test_live_needs_incidents_view`.
7. Audit: the snapshot row is written in the incident's transaction and named in its audit row; refresh audits session revoke and create (no token values). Assertions added in `tests/test_vision_service.py` and `test_access.py`.
8. Zone owner skips disabled cameras (lowest enabled camera id, as vision). Test `test_disabled_lowest_camera_is_not_the_owner`.

## Next task
P3-05 detection view for Admins (`docs/TASKS.md` Phase 3). P3-04 one-connection check (vision, buffer and two browsers on one go2rtc stream) is checked by hand later with real cameras.

## Last done
- Screens: Live says People / Video with an "i", off cameras are grey "Off" tiles, "No zone" chip; Zones says "Camera is off" / "No picture"; Today has a setup checklist; Cameras list has a health dot (from zone states: no zone means no dot); Incidents screen (filter, paging, snapshot via new `GET /incidents/{id}/snapshot`, media folder `SAMPATI_MEDIA_DIR`, acknowledge, resolve, marks); Settings screen of all site-level registry values. Tests: `frontend/src/features/{incidents,settings,today}`, `backend/tests/test_incident_snapshot.py`. No timeline route. Not seen in a browser.
- P3-08 local buffer: `buffer/` process (stream copy to one-minute `.mkv`, reconnect with growing waits, prune by age then by free disk), registry keys `buffer.*`, fourth child of `tools/start.py`, import-linter contract; tests use fake packets, fake disk and a clip file. Not run against a real go2rtc stream (D32).
- P3-06 zone drawing: `GET /cameras/{id}/picture` (go2rtc `/api/frame.jpeg`, not verified with a real go2rtc), `/api/v1/zones` list, feet, create, patch, delete on the draft only (a new draft starts as a copy of the published zones and rules, rule version set to the draft number; crossing or under 3 corners refused with 422), `foot_points` ring table (migration 0009, positions only, `zone.feet_dots_kept`), Zones screen. Tests: `backend/tests/test_zones.py`, `frontend/src/features/zones/zones.test.tsx`.
- P3-04 live view: `tools/go2rtc_config.py` (git-ignored `local/go2rtc.yaml`, loopback only, logs only a count), `tools/start.py` starts go2rtc before vision (skips with a line if the binary is missing), `backend/app/modules/live_video` (WS relay, login and `cameras.view`, new package `websockets`), zone states now carry polygon and camera id, Live screen (grid 1, 4 or 9, MSE, zone outlines, H.265 message). Binary facts in D31. Tests: `backend/tests/test_live_video.py`, `tools/tests/test_start.py`, `frontend/src/features/live/live.test.tsx`. Not seen with a real camera.
- P3-05 Detection view: vision writes the checked frame (heads blurred, zone outlines by state, person boxes, top bar) to `local/detection/<camera id>.jpg` after each check (`vision/debug_frame.py`, thread pool, skipped while busy); `GET /api/v1/cameras/{id}/detection`, `/detection/status`, `/detection/stream` (MJPEG) need `cameras.detection_view` (migration 0010, Owner and Admin); old frame shows Can't see; Live screen has a Detection/Video toggle and an activity feed; Settings screen sets checks per second per camera. Tests: `vision/tests/test_debug_frame.py`, `backend/tests/test_detection_view.py`, `live.test.tsx`. Feed lines have no people counts or rule seconds (the API gives neither). Not seen with a real camera.
- P3-03 live cameras in vision: `vision/live_loop.py` (go2rtc restream URL without login, open and read timeouts, reconnect with doubling waits, a 1 s tick while no frame arrives), `CameraRunner.process/tick`, `Pipeline.stalled`, health thresholds and reconnect settings read from the registry by `SetupReader` (camera overrides respected; help text and SETTINGS already existed). A stalled camera writes Unknown zone and camera periods (no Empty, no incident, no watermark change); Healthy returns after reconnect. Tests: `vision/tests/test_live_loop.py` (fake clock, fake stalling source), `tests/test_live_stall.py` (real store, throwaway DB), `backend/tests/test_today_states.py` (API shows Unknown). Not verified with a real camera or go2rtc (P3-04). Known: about 1 s of Empty while the tracker warms up after Healthy returns (D30 note).
- P3-01 real probe checked on 19 December 2026 against the Office floor camera (stored login, one attempt): OK, sub stream hevc 1920x1080 at 25 fps. The sub streams are H.265, so browser live view needs the H.265 path in P3-04.
- P3-01 camera wizard: routes under `/api/v1/cameras` (list, get, create, edit, enable, disable, test), `probe.py` (PyAV, one attempt, five plain reasons, `camera.test_timeout_seconds`), `wizard.py`, migration 0008 (`cameras.view`, `cameras.edit`), privacy tick required and audited, `/cameras` page with a 3-step wizard (add and edit), switch-on asks for the tick again. Tests use a fake probe; the real probe only ran against a closed local port. Not verified against a real camera (no logins tried).
- P3-02 camera logins stored safely: migration 0007 (stream fields, `password_enc`, privacy columns; vision role cannot SELECT the password), `contracts/redact.py` filter on backend and vision log handlers, encrypted password in the cameras service (`create_rtsp_camera`, `update_login`, internal `stream_url`), `CameraOut.has_password`, `python -m tools.import_cameras_db` (5 cameras imported to the dev DB, disabled). No camera routes exist yet, so the route test checks the OpenAPI spec and schema. `contracts/db/tables.py` has no cameras table, so unchanged.
- One-command start: `tools/start.py` (database, tables, demo data, screens, API and vision together); README "Start everything". Checked on 19 December 2026: health ok, vision on CUDA. Fixed: page stuck on Loading after reload; a watermark ahead of now is not trusted. e2e now also checks Can't see after the clip and a reload.
- Phase 2 built: Postgres 18.7 dev DB, migrations 0001 to 0006, settings registry, access (Argon2, JWT, lockout, roles), cameras, zones, rules and published versions, rule engine, vision service writing to the database, incidents API, live channel (SSE), frontend scaffold, Today screen, end-to-end thin slice (`pnpm -C frontend e2e`, screenshot `docs/benchmarks/phase2-today.png`).
- Phase 1 benchmarks: `docs/benchmarks/2026-12-18-detector.md`, `2026-12-18-gate-accuracy.md` (95.0%, PASS).
- Limits: vision needs a restart for zone changes (only rules reload); a zone on several cameras is written by its first camera (lowest id); file cameras only; no second login step for Owner and Admin yet.

## Blockers
- Recorder view-only login in `.env` for the recorder part of P1-14.
- Use `.venv/Scripts/python` (3.12).

## Resuming in a new session or account
- Same PC: open this folder, read this file, then the next task. Run `git status` first.
- Not in git (rebuild if missing): `.venv` (`py -3.12 -m venv .venv` then `pip install -e ".[dev,backend,vision]"`; dev database: README "Backend dev start"), `.venv-export` (`tools/requirements-export.txt`), models (`tools/export_model.py`), test clips (`tools/fetch_test_clip.py`, `tools/record_clip.py`).
- Dev database: `tools/dev_env.py` makes `local/dev.env` (run it again on an existing file to add `SAMPATI_VISION_PASSWORD`), then `docker compose` and `alembic upgrade head`, then `tools/seed_demo.py`.
- First login: `python -m backend.app.modules.access.cli create-owner --username NAME`.
- Camera logins: encrypted in `secrets/cameras.enc`, key in `~/.sampati/secret.key` on this PC only. On another PC run `tools/import_cameras.py` again.
- Rule: cam-era is used only for camera addresses and logins (DECISIONS D14).
