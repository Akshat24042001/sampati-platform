# Tasks

Status: [ ] open, [x] done. "Who" is the model that builds it. Every task ends with `python tools/check.py` passing, a commit and a PROGRESS update. Requirement IDs are in `docs/SPEC.md`.

## Phase 1: Proof (B 11). No interface, no database.

### P1-01 [x] Repo skeleton and checks
- Goal: Python 3.12 project, `tools/check.py` running ruff, mypy, import-linter, pytest and the licence check, printing failures only.
- Files: `pyproject.toml`, `tools/check.py`, `tools/licence_check.py`, `.importlinter`, `.gitignore` (`.env`, `tests/clips/`, models), `.env.example`, `contracts/__init__.py`, `vision/__init__.py`, `tests/test_licence_check.py`
- B: 2.2, 7.1, 7.2. R: R43, R11
- Pass: `py -3.12 tools/check.py` exits 0; a test feeding a fake GPL package makes the licence check fail; import-linter rule "vision must not import backend" exists.
- Who: Sonnet

### P1-02 [x] Shared types
- Goal: Pydantic types for Frame meta, Detection, Track, ZoneDef (polygon, min, max), ZoneCount, CameraHealth (Healthy, Unknown + reason).
- Files: `contracts/vision.py`, `contracts/tests/test_vision.py`
- B: 3.2, 3.3. R: R1, R2
- Pass: tests reject a polygon with under 3 points and a count below 0.
- Who: Sonnet

### P1-03 [x] Video source
- Goal: `VideoSource` interface, PyAV source for files and RTSP, sampling to N per second by timestamp, `FakeSource`.
- Files: `vision/sources/base.py`, `vision/sources/pyav_source.py`, `vision/sources/fake.py`, `vision/sources/tests/test_sources.py`
- B: 2, 3.2. R: R9, R11
- Pass: test writes a 10 s 25 fps clip with PyAV and reads 50 frames at 5 per second (+/- 1). No RTSP address appears in any log line (test with a fake URL containing a password).
- Who: Sonnet

### P1-04 [x] Model export tool
- Goal: separate tool environment (torch + rfdetr) exports Nano and Small to ONNX, writes hash and input size to `models/manifest.json`.
- Files: `tools/export_model.py`, `tools/requirements-export.txt`, `tools/tests/test_export_parity.py`
- B: 2, 2.2. R: R10
- Pass: on 20 frames, ONNX boxes match PyTorch boxes within 1 pixel and scores within 0.01. Runtime `pyproject.toml` has no torch.
- Who: Sonnet (Opus if parity fails twice)

### P1-05 [x] Detector
- Goal: `Detector` interface, ONNX detector (provider order from config), person class only, confidence and smallest size filters, ignore areas, `FakeDetector`.
- Files: `vision/detect/base.py`, `vision/detect/onnx_detector.py`, `vision/detect/fake.py`, `vision/detect/tests/test_detect.py`
- B: 2, 4.2. R: R10, R11, R15
- Pass: fixture image with people gives at least one person; filters tested with the fake; runs with CPU provider and CUDA provider on this PC.
- Who: Sonnet

### P1-06 [x] Tracker
- Goal: `Tracker` interface wrapping ByteTrack from `trackers`, `FakeTracker`.
- Files: `vision/track/base.py`, `vision/track/bytetrack.py`, `vision/track/fake.py`, `vision/track/tests/test_track.py`
- B: 2. R: R11
- Pass: synthetic box moving across 50 frames keeps one ID.
- Who: Sonnet

### P1-07 [x] Zones, smoothing, clock
- Goal: foot point, point-in-polygon (edge counts inside), per-zone count, median smoothing window, two-camera higher healthy count, injected clock.
- Files: `vision/zones/geometry.py`, `vision/zones/counter.py`, `vision/clock.py`, `vision/zones/tests/test_zones.py`
- B: 3.2, 3.3, 11.1. R: R12, R13, R14, R18, R1
- Pass: tests for on-the-line, two overlapping people, one missed frame not changing the count, two cameras not adding, all-cameras-unknown gives Unknown (not 0). One simulated hour runs under 1 s.
- Who: Sonnet

### P1-08 [x] Picture health
- Goal: health checker: no frames, frozen, dark, blurred, moved, each with a reason; thresholds passed in (registry keys later).
- Files: `vision/health/checker.py`, `vision/health/tests/test_health.py`
- B: 1.2, 3.2. R: R1, R2
- Pass: synthetic frames trigger each reason; recovery returns Healthy; Unknown zone never reports 0.
- Who: Sonnet

### P1-09 [x] Clip runner
- Goal: CLI: clip + zones JSON in, per-10-second-block counts CSV out, plus sample annotated frames.
- Files: `tools/run_clip.py`, `vision/pipeline.py`, `tests/test_pipeline.py`
- B: 3.2. R: R9 to R15
- Pass: integration test with FakeDetector gives the expected CSV; real run on a sample clip finishes and writes the CSV.
- Who: Sonnet

### P1-10 [x] Hand count template and scorer
- Goal: generate a blank hand-count CSV per block; score predicted vs hand counts by rule A3.
- Files: `tools/label_template.py`, `tools/score.py`, `tools/tests/test_score.py`
- B: 11. R: R16
- Pass: fixture CSVs give the exact expected percentage.
- Who: Haiku

### P1-11 [x] Benchmark
- Goal: per model and provider: decode, preprocess, inference, total, p50 and p95, and simulated N cameras; writes `docs/benchmarks/<date>.md`.
- Files: `tools/benchmark.py`, `tools/tests/test_benchmark.py`
- B: 2.4. R: R17
- Pass: report exists for Nano and Small on CUDA (RTX 3050), CPU and OpenVINO-on-CPU, with the 15 ms target line.
- Who: Sonnet to build, Haiku `runner` to run

### P1-12 [x] FFmpeg build check
- Goal: record the configure flags of FFmpeg inside the PyAV and opencv-python wheels; flag `--enable-gpl` or nonfree.
- Files: `tools/ffmpeg_licence.py`, `docs/DECISIONS.md` (D6)
- B: 2.2. R: R43
- Pass: D6 updated with the real flags and a verdict.
- Who: Haiku

### P1-14 [~] Camera import and recorder playback test
- Goal: import camera addresses and logins from cam-era's encrypted store (data only, no cam-era code) into Sampati's own encrypted store without printing them; record a 10-minute clip from "Office floor" sub stream; with Akshat's view-only recorder login from `.env`, confirm 192.168.1.200 is the recorder, list recorded ranges (ISAPI search), play back 5 minutes over RTSP, and measure: playback speed vs real time, stream size and codec, key frame spacing, clock offset of recorder and cameras. Read only, no settings changed, at most one login attempt per device.
- Files: `tools/import_cameras.py`, `tools/record_clip.py`, `tools/recorder_probe.py`, `docs/benchmarks/recorder-<date>.md`, tests with fake responses
- B: 3.5, 2.4. R: R53, R56, R60
- Pass: clip saved under `tests/clips/`; a camera stall after connect (pull its cable or block it) makes `read()` return None within the read timeout; report shows the four measures; a test proves no log line contains a password.
- Who: Sonnet (blocked on SPEC Q8 for the recorder part)

### P1-13 [x] Phase 1 gate
- Goal: run the office clip from P1-14, score it, compare speed, run `reviewer`, tag `phase-1`.
- Files: `docs/benchmarks/`, `docs/PROGRESS.md`
- B: 11. R: R16, R17
- Pass: accuracy at least 90% of blocks and speed target met, or numbers and options shown to Akshat and a decision recorded.
- Who: Opus

## Phase 2: Thin slice (B 11). Starts only after the Phase 1 gate.

### P2-01 [x] Database and migrations
- Goal: Compose file with PostgreSQL, async SQLAlchemy, Alembic, separate migration user and app user, `site_id` pattern.
- Files: `infra/compose.dev.yml`, `backend/app/core/database.py`, `backend/alembic/*`, `backend/pyproject.toml`
- B: 6.1, 7.1. R: R40
- Pass: `alembic upgrade head` then `downgrade base` on a fresh database both work.
- Who: Sonnet

### P2-02 [x] Core: config, errors, replies, logs
- Goal: settings from env, reply envelope, error handler, JSON logs with correlation id, paging helper.
- Files: `backend/app/core/config.py`, `errors.py`, `responses.py`, `logging.py`, `backend/app/main.py`, tests
- B: 6.2, 8. R: R34, R42
- Pass: tests show `{"data","error"}` for 200, 404, 422 and 500, and one id across a request's log lines.
- Who: Sonnet

### P2-03 [x] Settings registry
- Goal: declaration list, level resolution with source, `setting_values` table, generated list/get/set API, limits check, audit in the same transaction.
- Files: `backend/app/core/registry.py`, `backend/app/modules/settings/*`
- B: 4.1, 4.2. R: R19, R20, R21, R22, R6
- Pass: tests for each level override, out-of-range rejected, "from Site" source shown, audit row written or rolled back with the change. Phase 1 and 2 keys from docs/SETTINGS.md declared.
- Who: Sonnet (Opus reviews the design first)

### P2-04 [x] Audit log
- Goal: `audit_log` model, service used by all modules, insert-only grant.
- Files: `backend/app/modules/logs/*`, migration
- B: 8. R: R6, R7
- Pass: as the app user, UPDATE and DELETE on `audit_log` fail in a test.
- Who: Sonnet

### P2-05 [x] Login and permissions
- Goal: users, roles, role_permissions, sessions; Argon2; lockout; refresh cookie; permission dependency; CLI to create the first Owner.
- Files: `backend/app/modules/access/*`, `backend/app/core/security.py`
- B: 9, 9.1. R: R37, R38
- Pass: tests for wrong password, lockout, refresh, logout, and a Viewer getting 403 on an Admin endpoint. Failed logins audited.
- Who: Sonnet

### P2-06 [x] Site, camera, zone and versions (minimal)
- Goal: tables and a seed command that creates one site, one file-based camera, one zone and one rule as published version 1.
- Files: `contracts/db/*`, `backend/app/modules/cameras/*`, `zones/*`, `rules/*` (models, repository, service only), `tools/seed_demo.py`
- B: 4.4, 6.1. R: R25, R40
- Pass: seed is idempotent; version 1 is read-only after publish (test).
- Who: Sonnet

### P2-07 [x] Rule engine and first measure
- Goal: rule schema in `contracts`, measure plugin interface, `people_in_zone`, `camera_health` event, evaluate with fake clock, cooldown, Unknown blocks firing.
- Files: `contracts/rules.py`, `vision/measures/*`, `vision/rules/engine.py`, tests
- B: 4.3, 1.2. R: R23, R24, R28, R1, R3
- Pass: tests: fires once after `for_seconds`, not again inside cooldown, never while Unknown, camera event raised on health loss.
- Who: Sonnet (Opus reviews interface first)

### P2-08 [x] Vision service writes to the database
- Goal: loop source to rules; write zone samples, state periods, health periods, incidents with explanation, blurred snapshot; poll for new versions; save the per-camera watermark (R55).
- Files: `vision/service.py`, `vision/store.py`, `vision/blur.py`, tests
- B: 3.2, 4.4, 8. R: R4, R8, R26
- Pass: with FakeSource and FakeDetector, an empty zone for the rule time creates exactly one incident with all explanation fields; snapshot head area is blurred (pixel test).
- Who: Sonnet

### P2-09 [x] Incidents API
- Goal: list, get, acknowledge, resolve, mark; auto-resolve; one-open constraint; idempotency key.
- Files: `backend/app/modules/incidents/*`, migration
- B: 6.3, 6.2. R: R29, R30, R31
- Pass: duplicate open insert fails at the database; same idempotency key returns the same incident; each change audited.
- Who: Sonnet

### P2-10 [x] Live channel
- Goal: `/api/v1/live` sends zone states and new incidents. Pick WebSocket or SSE and record it.
- Files: `backend/app/modules/live/*` (or under `health`), tests
- B: 6.2. R: R35
- Pass: test client receives a new incident within 2 s of insert.
- Who: Sonnet

### P2-11 [x] Frontend scaffold
- Goal: Next static export, tokens from ui-reference, self-hosted fonts (no CDN, R52), shadcn, English language file, generated API types, `api.ts`, TanStack Query, Zustand login state, login page, layout and nav.
- Files: `frontend/*`
- B: 5.1, 5.2, 6.2, 7.1. R: R36, R44, R45
- Pass: `next build` exports; ESLint and Vitest pass; type generation runs from the live OpenAPI file; a lint rule or test fails on a hex colour in a component.
- Who: Sonnet

### P2-12 [x] Today screen
- Goal: open problems with Acknowledge, shift strip for the zone, trust card, aid-only line, loading, empty and error states.
- Files: `frontend/src/features/today/*`, `frontend/src/app/today/*`, language file
- B: 5.3, 9. R: R46, R47, R51
- Pass: Vitest for each state; screenshot matches the reference layout.
- Who: Sonnet

### P2-13 [x] Phase 2 gate
- Goal: Playwright: seed, run clip where a person leaves the zone, log in, see the explained incident on Today, acknowledge. Run `reviewer`, tag `phase-2`.
- Files: `frontend/e2e/thin_slice.spec.ts`, `docs/PROGRESS.md`
- B: 11. R: R4, R30, R47
- Pass: Playwright passes; screenshot saved; reviewer PASS.
- Who: Opus (gate), Haiku `runner` (runs)

## Phase 3: Cameras and zones (B 3.4, 3.5, 6.1, 9, 11). Starts only after the Phase 2 gate. Design: D30.

### P3-02 [x] Camera logins stored safely
- Goal: cameras get stream fields (host, port, main and sub paths, username) and an encrypted password column (AES-GCM, key file outside the database, `contracts/secret_store.py` key). A redaction filter on every log handler masks `user:pass@` in any URL. Import the existing cameras from `secrets/cameras.enc` (P1-14) into the database as `rtsp` cameras, disabled, without printing logins.
- Files: `backend/app/modules/cameras/*`, migration 0007, `contracts/redact.py`, `backend/app/core/logging.py`, `vision/config.py` logging, `tools/import_cameras.py`, tests
- B: 6.1, 8. R: R41
- Pass: API replies never contain a password (test on every camera route); a test logs an RTSP URL with a password through backend and vision logging and finds no password; the column holds ciphertext only; audit rows name the change but not the value.
- Who: Sonnet

### P3-01 [x] Camera wizard
- Added 24 December 2026 (D54): find cameras on the network, find the stream path, first login and empty site at start, `docs/NEW_SITE.md`.
- Goal: Admin adds or edits a camera in steps: address and login, test (connect to the sub stream once, read codec, size and frame rate, grab one picture), privacy confirmation (no toilets, changing or rest areas; required, audited with user and time), save. Test failures get plain reasons: cannot reach the address, wrong login, wrong stream path, timed out, codec not supported. One test attempt per click, never guesses logins.
- Files: `backend/app/modules/cameras/{router,service,probe}.py`, `frontend/src/features/cameras/*`, `frontend/src/app/cameras/*`, language file, tests with a fake probe
- B: 4.2, 9. R: R41, R50
- Pass: each failure reason has a test; saving without the privacy tick is refused by the API; Vitest for each wizard step and error; the test picture is shown and never stored.
- Who: Sonnet

### P3-03 [x] Live cameras in vision, health in the registry
- Goal: vision reads `rtsp` cameras (through go2rtc once P3-04 lands, directly until then), with reconnect and growing waits. Health thresholds (read timeout, freeze, dark, blur, view moved) come from the settings registry with "i" help text. A stalled or unplugged camera makes its zones Unknown within 15 s, and no Empty is written for that time.
- Files: `vision/sources/*`, `vision/camera_runner.py`, `vision/setup_reader.py`, `backend/app/core/registry_defs.py`, `backend/app/modules/settings/lang/en.json`, tests with a stalling fake source
- B: 3.2, 3.3, 3.5. R: R2, R49
- Pass: fake source that stops: zone Unknown within 15 s in the database and on `/api/v1/zones/states`; no Empty period and no incident during the stall; reconnect brings Healthy back.
- Who: Sonnet

### P3-04 [x] Live view through go2rtc
- Goal: go2rtc (pinned version, MIT) runs as a fourth part, bound to 127.0.0.1 only, one connection per camera. Its config is generated from the database by a tool into git-ignored `local/go2rtc.yaml` (holds the passwords; never logged). vision and the buffer read `rtsp://127.0.0.1:8554/<camera id>`. The API proxies the browser's live stream with login and `cameras.view` checks. Live screen: grid of 1, 4 or 9, zone outlines and state on top, plain message for H.265 sub streams. `tools/start.py` starts go2rtc.
- Files: `tools/go2rtc_config.py`, `backend/app/modules/live_video/*`, `frontend/src/features/live/*`, `tools/start.py`, README, tests
- B: 3.1, 3.4. R: R48
- Pass: go2rtc answers only on 127.0.0.1; the API refuses live video without login; H.265 message test; one camera connection while vision, buffer and two browsers watch (counted in go2rtc's stream info; checked by hand later, needs real cameras).
- Who: Sonnet. Needs Akshat's yes to download the go2rtc binary.

### P3-05 [x] Detection view for Admins
- Goal: vision keeps the last checked frame per camera with boxes and zone outlines burnt in, heads blurred, in memory and a small file under `local/`; Admin screen shows it with the time it was checked.
- Files: `vision/camera_runner.py`, `vision/debug_frame.py`, `backend/app/modules/cameras/router.py`, `frontend/src/features/live/detection-view.tsx`, tests
- B: 3.4, 9. R: R48
- Pass: only `cameras.detection_view` sees it; heads blurred in the saved frame (test); frame age shown, and an old frame says so.
- Who: Sonnet

### P3-06 [x] Zone drawing
- Goal: draw and edit zone shapes on a frozen picture of the camera, with dots for recent feet positions to show where people really stand; saves into a draft version (P2-06), publish stays separate.
- Files: `frontend/src/features/zones/*`, `backend/app/modules/zones/*`, `vision` sample feet writer, tests
- B: 4.2, 4.4. R: R25
- Pass: draw, move a corner, delete, save to draft; a shape with crossing lines is refused with a plain reason; Vitest for the editor; vision picks up the published shape after a restart (hot reload is P4-05).
- Who: Sonnet

### P3-08 [x] Local buffer
- Goal: a separate `buffer` process copies each sub stream (from go2rtc) into one-minute files with no re-encode, keeps a set number of hours (registry), and deletes the oldest first when free disk falls under a registry limit.
- Files: `buffer/*`, `contracts/buffer.py`, `tools/start.py`, tests
- B: 3.5. R: R54
- Pass: files are one minute (plus or minus one key frame gap) and play; pruning by age and by disk tested with a fake disk; killing `vision` leaves the buffer writing.
- Who: Sonnet

### P3-07 [ ] Phase 3 gate: unplug test
- Goal: with real cameras through go2rtc, unplug (or Akshat blocks) one camera: its zones show Can't see within 15 s, no Empty alert; plug back: Healthy again. Automated version with a stalling source in CI. Run `reviewer`, tag `phase-3`.
- Files: `tests/test_unplug.py`, `docs/benchmarks/phase3-unplug.md`, `docs/PROGRESS.md`
- B: 11. R: R49
- Pass: measured time to Can't see under 15 s on a real camera; no incident; reviewer PASS.
- Who: Opus (gate), Akshat pulls the cable

## Next plan (written 2026-12-23, in this order)

### Phase A: demo ready (today)
- A-01 [ ] Browser test every screen at desktop and 375 px phone width: Today, Live, Alerts, Zones (guided flow, Ignore), Rules (side panel, Advanced), Permits, Reports, Cameras, Safety kit, Training, Settings. Fix what breaks. Needs Akshat signed in on the browser pane. Who: Opus.
- A-02 [x] Undo of a zone change also puts back its purpose (today the purpose is a setting outside the version, so Undo misses it). Fix: keep the purpose in the version's zone snapshot and restore it with the zone. Who: Sonnet.
- A-03 [x] Open one alert by link: Alerts screen reads `?id=`, opens that alert; pop-ups and Telegram links use it. Who: Sonnet.
- A-04 [x] After a save, show "Cameras are using this now" once vision reports the new version (closes P4-05). Who: Sonnet.
- A-05 [x] Demo script in `docs/DEMO.md`: the three asks (no movement, restricted entry, safety kit), what to show, what to say about limits. Who: Opus.
- A-06 [x] Zones are areas, meaning lives in rules (D51). Zones with an old purpose but no matching rule (Working, Office floor) need rules from the owner. Who: Opus.
- A-07 [x] Details, forms and results open in a side panel or dialog, never under the list; phone rows stack; plainer corner text. Not seen in a browser. Who: Sonnet.
- A-08 [x] Users screen: list, add, set role, reset password, switch off. Audit entry for each change. No one can lock themself out; the last Owner can never be removed. Owner and Admin only. Who: Sonnet.
- A-09 [x] Change log screen on `GET /api/v1/logs/audit`, plain words, filter by person, type and dates. Owner and Admin (audit.view). Who: Sonnet.
- A-10 [ ] Alert times: each alert stores when the condition began (start of the waiting time) and when it ended; the alert panel shows "from 14:02:10 to 14:05:40 (3 min 30 s)", or "still going". Reports use the real span. Who: Opus.
- A-11 [ ] Picture strip: 3 to 5 blurred frames spread over the waiting time (start, middle, alert), shown in the alert panel. Same blur, storage and delete-after rules as the snapshot. No video (load on the PC and DPDP); the panel names the camera and time to replay on the recorder. Video clips stay a later, opt-in idea. Who: Opus.

### Phase B: alerts people can rely on
- B-01 [ ] Escalation (P5-03 rest): if an alert of priority X is not marked "I'm on it" within N minutes, send it again to the next contact group; settings per priority. Who: Opus.
- B-02 [ ] Offline summary (P5-03 rest): when Telegram cannot be reached, keep the messages and send one summary when it is back. Who: Sonnet.
- B-03 [~] Unattended restart (P5-08): Sampati starts with Windows, Docker first, reconnects cameras with growing waits; cameras start as Unknown. Built and tried with a stand-in (D62). Open: turn it on for the real app, restart the PC, then cut its power. Who: Opus.
- B-04 [ ] Phase 3 gate unplug test (P3-07). Akshat unplugs one camera. Who: Opus.

### Phase C: new checks (Preview, never a replacement for certified systems)
- C-01 [ ] Person down: a person lying on the floor and not moving for N seconds in a zone (box shape plus stillness, zone count only, no identity). Test on clips first. Who: Opus.
- C-02 [ ] Smoke and flame Preview: text prompts on the existing kit model on a slow schedule; test on real clips first, report false alarms honestly; screen says it does not replace a fire alarm (IS 2189). Who: Opus.
- C-03 [ ] Remaining measures (P4-02): longest stay, time since last person, line crossings. Who: Sonnet.

### Phase D: planning and reports
- D-01 [ ] Holidays and named shifts in rule time windows (P4-03 rest). Who: Sonnet.
- D-02 [ ] Busiest hours weighted by time, not by samples (D44 known limit). Who: Sonnet.
- D-03 [ ] Reports print and PDF and Excel export (P6-01). Who: Sonnet.
- D-04 [ ] Email channel (P5-02 rest). Who: Sonnet.

Then the Later phases below (catch-up, installer, backup, security).

## Later phases (one line each; detail written before the phase starts)
- P3-09 (moved from Phase 3 on 2026-12-20, one camera at 5 checks/s runs fine) Picture preparation on the graphics card; re-run the benchmark. R17, D23
- [x] P4-01 Sentence rule builder (people in zone, templates, D35). R23
- [x] P4-08 People not moving in a zone (`people_still_in_zone`, zone count only, D34, D37); rule builder "No movement" template, seconds or minutes.
- [x] P4-09 Safety kit check, Preview (`people_missing_ppe`, D34, D38): items screen, Test on a camera, rule items, "Safety kit" template, orange "No helmet" in the detection view.
- P4-02 Remaining measures: longest stay, time since last person, line crossings. R24
- [x] P4-03 Schedules, shifts, holidays, midnight crossing. R40 (rule time windows with midnight crossing, D42; permits to work, D43; holidays and named shifts not built)
- P4-04 Replay on clips and on 24 h of counts. R5
- [x] P4-05 Draft, publish, see changes, undo, hot reload (D36), on-screen confirm that vision loaded it (A-04). R25, R26
- P4-07 Capacity check before publish, using the box benchmark. R64
- P4-06 Gate: publish and undo without restart, 50 staged events at least 95%. R5, R26
- P5-01 Worker and jobs table. R32
- P5-02 Telegram, email, WhatsApp Cloud API channels. R32 (Telegram done, D39; WhatsApp built, D63, first real send still open; email still open)
- P5-03 Escalation, hourly cap, grouping, offline summary. R32, R33 (hourly cap, repeats instead of new alerts, clear-after and one Telegram summary done, D45; escalation and the offline summary still open)
- P5-04 Incident review screen with keyboard keys and clips. R30 (basics done: list, status filter, paging, blurred snapshot, acknowledge, resolve, marks; keys and clips still open)
- P5-06 [~] Catch-up jobs (D53): gap detection, two-pass check of the local buffer then the recorder, found-later alerts. Built, database tests pass. Real recorder measured and rehearsed, its clock corrected (R60). Open: a whole night on the real app, timer carry-over into live (R59). R56, R57, R59, R60
- P5-07 [~] Late findings summary on Telegram and the "Found later" mark on Alerts (D53). Built, database tests pass. Open: a line on Today. R58
- P5-09 SMS (USB GSM modem) and phone call channels. R63
- P5-08 [~] Unattended restart: service autostart, reconnect with growing waits, booting cameras Unknown. See B-03, D62. R61
- P5-05 Gate: internet off 10 minutes, nothing lost or doubled. Then cut the Sampati box's power for 30 minutes during a staged event with the recorder on: after restart the event appears as found after restart, with one summary alert and no live duplicate. Then cut all power: gap shows "Power cut", no Empty alert. R33, R56 to R61
- PL-01 Pilot line: 5 office days, under 3 false alerts per camera per day.
- P6-01 Reports with print, Excel, PDF, schedule.
- P6-02 Roles grid and second login step. R38, R39
- P6-03 Full settings screen generated from the registry, with bulk edit and an "i" help icon on every value. R19, R22, R65 (basics done: grouped site-level values, "i" help, Changed badge, reset, Owner-only; bulk edit still open)
- P6-04 Four logs screens and export.
- P6-05 System health screen.
- P6-06 Templates as data files. R27
- P6-07 [~] Gujarati and Hindi, checked by a native reader. Built, with nine more languages, all covering every screen (D61, D64). Open: the native reader check. R45
- P6-08 Ctrl K search, setup checklist, false-alert suggestions.
- P7-01 Installer, Caddy HTTPS, three runtime images with PyAV built on LGPL FFmpeg (D6), BIOS power-on check, UPS setup guide, no internet requests. D5, R52
- P7-02 Backup and tested restore.
- P7-03 Update and roll back, online and from an offline USB bundle. R62
- P7-04 Security check, 72 h soak, power-cut recovery.
