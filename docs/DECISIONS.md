# Decisions

Each entry: choice, reason, rejected, version, licence. Versions checked on 18 December 2026 against PyPI, npm, GitHub releases and Docker Hub (the official registries). Pin these in lock files at scaffold time; if a newer patch exists then, record the change here.

## D1. Versions and licences (B 2)

### Python
| Package | Version | Licence | Note |
|---|---|---|---|
| rfdetr | 1.13.2 | Apache-2.0 | Nano to Large only. `rfdetr[plus]` (Atto, Femto, Pico, XL, 2XL) is PML 1.0, banned. Pulls torch, so export tool only (D4) |
| trackers | 2.7.1 | Apache-2.0 | Blueprint saw 2.7.0. Pulls opencv-python and supervision |
| supervision | 0.34.0 | MIT | Via trackers |
| opencv-python | 5.1.0.95 | Apache-2.0 | Via trackers. Wheels bundle FFmpeg and Qt: licence of bundled build not verified (D6) |
| onnxruntime | 1.32.0 | MIT | CPU build |
| onnxruntime-gpu | 1.32.0 | MIT | NVIDIA build. CUDA and cuDNN version needs not verified |
| onnxruntime-openvino | 1.24.1 | MIT | Intel build. Lags main ORT by many releases (last release February 2026) |
| openvino | 2026.5.1 | Apache-2.0 | Fallback if onnxruntime-openvino stays behind |
| av (PyAV) | 19.1.0 | BSD-3-Clause | Requires Python 3.12+. Bundled FFmpeg build licence not verified (D6) |
| numpy | 2.5.5 | BSD-3-Clause and others | Requires Python 3.12+ |
| fastapi | 0.168.3 | MIT | |
| uvicorn | 0.58.0 | BSD-3-Clause | |
| pydantic | 2.14.4 | MIT | |
| sqlalchemy | 2.1.10 | MIT | |
| alembic | 1.20.1 | MIT | |
| asyncpg | 0.32.0 | Apache-2.0 | |
| argon2-cffi | 25.1.0 | MIT | |
| PyJWT | 2.15.1 | MIT | Access token (D24). Checked with pip index 18 December 2026; licence per upstream, not read from the wheel |
| httpx | 0.29.0 | BSD-3-Clause | Test client and alert calls |
| ruff | 0.17.8 | MIT | |
| mypy | 2.5.0 | MIT | |
| pytest | 9.2.0 | MIT | |
| import-linter | 2.18 | BSD-2-Clause | |
| pip-licenses | 6.0.2 | MIT | For the licence check (D7). Excludes Python 3.10 and 3.11 patch versions, fine on 3.12 |
| yolox | 0.3.0 | Apache-2.0 | Fallback only. Last release April 2022, unmaintained |
| pydantic-settings | 2.16.4 | MIT | Checked with pip index 18 December 2026; licence per upstream, passes the licence check |
| greenlet | 3.5.6 | MIT and PSF | Via `sqlalchemy[asyncio]`, needed for the async engine |

### Frontend (npm)
| Package | Version | Licence |
|---|---|---|
| next | 16.5.3 | MIT |
| react | 19.3.1 | MIT |
| typescript | 5.9.3 (was 7.1.2) | Apache-2.0. Changed at scaffold (P2-11): openapi-typescript 7.13.0 needs the TypeScript 5 compiler API (peer `^5.x`) and crashes on 7.1.2. 5.9.3 works with Next 16.5.3 build and `tsc --noEmit` |
| tailwindcss | 4.3.5 | MIT |
| shadcn (CLI) | 4.24.1 | MIT |
| @tanstack/react-query | 5.108.8 | MIT |
| zustand | 5.1.0 | MIT |
| konva / react-konva | 10.14.0 / 19.3.2 | MIT |
| recharts | 3.11.3 | MIT |
| openapi-typescript | 7.13.0 | MIT |
| eslint | 10.17.0 | MIT |
| vitest | 5.1.2 | MIT |
| @playwright/test | 1.66.1 | Apache-2.0 |

### Services
| Item | Version | Licence |
|---|---|---|
| go2rtc | 1.11.0 (blueprint saw 1.10.0) | MIT |
| Caddy | 2.11.9 | Apache-2.0 |
| PostgreSQL image | 18.7 (17.12 also current) | PostgreSQL licence |
| Ubuntu LTS, Docker Compose | not verified | |

## D2. Dev machine (checked, read only)
Windows 10 Pro, Intel i7-8700, 16 GB RAM, NVIDIA RTX 3050 6 GB (driver 617.42, CUDA 13.4 user-mode). Python 3.12 and 3.10 installed (default `python` is 3.10). Node 24.20, npm 11.19, pnpm 9.15. Docker 29.8 installed but Docker Desktop not running. WSL2 Ubuntu present, stopped. Intel UHD 630 graphics not visible, likely off in BIOS, so OpenVINO can only be tried on CPU here. No `visitor_counter.py` found.

## D3. Python 3.12, not 3.11
Reason: PyAV 19.1 and numpy 2.5 require 3.12 or newer. B 7.4 allows the lowest version all packages support. Rejected: 3.11 with older PyAV (loses fixes), 3.13 (no need). Run with `py -3.12`.

## D4. PyTorch only in the model export tool
RF-DETR installs PyTorch. The running `vision` uses ONNX Runtime only. A separate tool environment exports Nano and Small to ONNX once and records the file hash. Reason: smaller image, one runtime path. Risk: pre and post processing must match PyTorch; P1-04 proves it. Rejected: running PyTorch in production.

## D4a. RF-DETR facts found in its source (P1-04)
Input 384x384 (Nano) and 512x512 (Small), RGB 0-1, plain bilinear stretch to a square (no letterbox), ImageNet mean and std, outputs `dets` (normalised cxcywh) and `labels` (logits, sigmoid per class), person = class 1, opset 17. ONNX matches PyTorch on detections above 0.3: Nano 0.0001 px, Small 0.19 px. A few low-score queries differ on Small, so detector tests compare detections, not raw queries. Weights fetched with curl (Python TLS to the weights server failed on this network), md5 matched rfdetr's published values.

## D5. Three runtime builds, one code path
onnxruntime, onnxruntime-gpu and onnxruntime-openvino cannot share one environment. Ship three images (cpu, nvidia, intel) from one codebase; provider order is a setting. Rejected: a single "universal" image.

## D6. FFmpeg licence: GPL for PyAV, LGPL for opencv-python (verified 2026-12-18)
Checked by `tools/ffmpeg_licence.py` on the installed wheels (av 19.1.0, opencv-python 5.1.0.95).

**PyAV (av 19.1.0): verdict GPL.**
- Versions: libavutil 61.19.100, libavcodec 63.24.100, libavformat 63.16.100, libavfilter 12.8.100, libswscale 10.5.100, libswresample 7.6.100, libavdevice 63.5.100.
- Source: `av._core.library_meta`, the same data `python -m av --version` prints.
- Licence string: "LGPL version 3 or later" (`--enable-version3`, no `--enable-gpl`, no `--enable-nonfree`).
- Configure line has `--enable-libx264` and `--enable-libx265`. Both are GPL-only in FFmpeg. The string has no `--enable-gpl`, which does not fit with those two flags. We do not resolve that here.
- The wheel ships `libx264-165-*.dll` and `libx265-*.dll` in `av.libs/`. `avcodec` imports both. These are GPL-2.0-or-later libraries, so the wheel as shipped is GPL-bound.
- The verdict rule counts `--enable-libx264` and `--enable-libx265` as GPL flags. This goes beyond the bare `--enable-gpl` rule because the shipped DLLs are real.

**opencv-python (cv2 5.1.0.95): verdict LGPL, partial evidence.**
- Versions: avcodec 63.1.102, avformat 63.1.102, avutil 61.1.102, swscale 10.1.102 (from `cv2.getBuildInformation()`, Video I/O section). FFMPEG is linked statically into `opencv_videoio_ffmpeg510_64.dll`.
- Configure line: not in the wheel. The only `--enable-` strings in the DLL belong to the bundled libvpx build, so we report it as not available.
- Licence string in the DLL: "libswscale license: LGPL version 2.1 or later". No GPL-only encoder library is bundled (no libx264 or libx265 in the cv2 folder).
- Bundled third-party notice (`cv2/LICENSE-3RD-PARTY.txt`) says "FFmpeg is redistributed within all opencv-python packages" and includes the LGPL 2.1 text.

**What to do.**
1. PyAV is GPL as shipped (bundled libx264 and libx265, which are encoders we never use: Sampati only decodes and remuxes). The shipped Docker image builds PyAV from source against our own FFmpeg configured with `--enable-version3`, its native decoders only, no `--enable-gpl`, no x264 or x265 (task P7-01). Installing at a client site is distribution, so "accept GPL privately" is not an option. Re-run `tools/ffmpeg_licence.py` inside the built image; the verdict must read LGPL. On the dev PC the wheel is fine. Tests encode with FFmpeg's native `mpeg4`, never x264, so they also run inside the LGPL image.
2. opencv-python: we decode with PyAV and never call cv2 video I/O. `opencv-python-headless` cannot replace it, because `trackers` requires `opencv-python` by name. Its FFmpeg is LGPL-2.1 with no GPL encoders, so it may ship; keep its licence notice in the image. Re-check after any version change.
3. Evidence is from the installed wheels, not from FFmpeg source. Re-run after each upgrade of av or opencv-python.

## D7. Licence check in `tools/check.py`
Fails on AGPL, GPL (not LGPL), Ultralytics, `rfdetr[plus]` or PML licences unless the package is listed here with a reason.

## D8. Opaque session tokens, not JWT
Random access token in memory, refresh token in httpOnly cookie, both looked up in `sessions`. Reason: instant logout and lockout, no extra package. Rejected: JWT (revocation needs a deny list anyway).

## D9. Shared tables live in `contracts`
`vision` and `backend` both write the same tables but `vision` may not import `backend`. ORM models for shared tables (zones, config_versions, zone_samples, state periods, health periods, incidents) go in `contracts/db`. Backend-only tables stay in their module.

## D10. Own point-in-polygon, no shapely
Ray casting is about 20 lines and fully testable. Rejected: shapely, an extra native package for one function.

## D11. Config reload by polling
`vision` polls `config_versions` every `vision.config_poll_seconds`. Reason: no raw SQL LISTEN, simple, survives database restarts. Rejected: LISTEN/NOTIFY.

## D12. Commits
No AI attribution lines in commit messages (Akshat's global rule). Commit on `main`, no new branches unless asked.

## D13. Offline and catch-up design (B 3.5)
Live reads cameras directly; recorder used for catch-up; separate local buffer process; per-camera watermark; catch-up reuses the replay engine at 1 check a second on key frames only; late findings sent as one summary. Reason: the only video that survives a Sampati outage is what another powered device recorded, so we keep our own buffer and use the recorder as second source. Rejected: reading live only through the recorder (single point of failure, and recorders limit connections); re-encoding the buffer (CPU cost); sending late alerts one by one (a flood of stale WhatsApps).

Research behind it (community sources, so treat as "to verify on our recorder" in P1-14):
- Hikvision playback over RTSP uses `/Streaming/tracks/<channel>01?starttime=...&endtime=...` in UTC; time format varies by firmware ([ipcamtalk](https://ipcamtalk.com/threads/playback-recorded-video-using-rtsp.41227/post-382229)).
- Recorded ranges are found with `POST /ISAPI/ContentMgmt/search`, which returns `playbackURI` per segment; download via ISAPI has reported 400 errors on some firmware ([syscom](https://soporte.syscom.mx/es/articles/13443861-para-desarrolladores-probar-acuseek-desde-isapi), [ipcamtalk](https://www.ipcamtalk.net/goto/post?id=136822)).
- Playback over RTSP may only run at real time; faster delivery is not confirmed ([Milestone forum](https://forum.milestonesys.com/t/increase-playback-download-speed-ffmpeg/9167)). This caps catch-up speed, so P1-14 measures it.
- Playback gives only the stream the recorder records (often main stream, larger) ([TP-Link FAQ](https://www.tp-link.com/en/support/faq/4677/)).
- PyAV can decode key frames only with `codec_context.skip_frame = "NONKEY"`; for H.264 only IDR frames are kept ([PyAV cookbook](https://pyav.basswood-io.com/docs/14.2/cookbook/basics.html), [FFmpeg ticket](https://trac.ffmpeg.org/ticket/9395)). Key frame spacing on our cameras not verified.
- Recorders usually resume after a power cut but not always; HDD errors after outages are reported. Hikvision recommends a UPS ([use-ip forum](https://www.use-ip.co.uk/forum/threads/hikvision-ds-7608ni-m2-8p-%E2%80%93-recording-failure-following-extended-power-outage.13120/), [Hikvision UPS guide](https://www.hikvision.com/content/dam/hikvision/mena/support/sira/howto/NVR-with-UPS-SNMP-.pdf)). So Sampati must also detect "recorder has no video for this range" and say so.

## D14. cam-era is a source of camera addresses and logins only
Akshat's rule: nothing in Sampati follows cam-era's design, code, models, settings or measurements. The only things taken from it are camera names, addresses, ports, stream paths and logins. Logins are read once by an import tool that calls the Windows data protection API directly (no cam-era code imported), and are then stored Sampati's own way (B 6.1: encrypted, key outside the database). Everything else in Sampati is designed from the blueprint and from our own measurements. Speed on this PC is unknown until P1-11 measures it.

## D15. Fonts and assets self-hosted
`docs/ui-reference.html` loads fonts from jsdelivr. The product must ship Instrument Sans and JetBrains Mono inside the build (both under the SIL Open Font Licence 1.1). Done in P2-11: latin variable `woff2` files in `frontend/public/fonts/` from the npm packages `@fontsource-variable/instrument-sans` and `@fontsource-variable/jetbrains-mono` 5.3.1 (npm licence field OFL-1.1, full licence text copied beside each font as `LICENSE-*.txt`). The packages themselves are not dependencies; only the files are kept. Only the latin subset ships, so Gujarati and Hindi text will need extra font files later.

## D16. HTTPS recommendation for Q3
With no internet, a public domain's DNS may not resolve on site. Recommend Caddy's internal CA with its root installed once per device during setup, and the box reached by its fixed LAN address. Akshat to confirm.

## D17. Akshat's answers and my calls (18 December 2026)
- Approval: Akshat said "you decide, and you can start implementing". Treated as APPROVED for Phase 1.
- Raw SQL allowed only inside Alembic migrations, for partitions and grants. Everywhere else the ORM.
- No UPS on site today. So any office power cut kills cameras and recorder too, and that time can only show "Power cut". A UPS for box, recorder, PoE switch and router is part of every install and of the setup checklist. The power-cut gate (P5-05) is staged with a UPS borrowed for the test, or by cutting only the box.
- Late high-severity alerts are sent one by one, marked late. Other late findings go in one summary.
- SMS and phone calls: later channels (P5-09), designed for now by keeping the channel interface small.

## D18. Positions in 0 to 1 frame coordinates; Unknown carries no number
Zones, boxes and points use normalised coordinates, so a zone stays right when a camera switches between sub and main stream or its resolution changes. Detectors convert pixels once. `ZoneCount` refuses a number when the state is Unknown and refuses a missing number otherwise, so "can't see" can never be stored as 0 (B 1.2 rule 1). Rejected: pixel coordinates (break on any resolution change).

## D19. Licence allowlist: scipy and matplotlib
The licence check reads full licence texts, so it flags packages that only mention GPL for a bundled part. scipy bundles libgfortran (GPL-3.0 with the GCC Runtime Library Exception, which permits closed programs). matplotlib's text names FreeType, dual licensed FTL or GPL-2.0, used under FTL. Both come in through `trackers` and `supervision`, are allowed with these reasons in `tools/licence_allowlist.json`, and stay out of any other exception. Not legal advice; recheck before the first paid site.

## D20. Office cameras as measured (P1-14, `docs/benchmarks/cameras-2026-12-18.md`)
- Sub and main streams are both HEVC (H.265) 1920x1080, 25 fps, about 1.9 Mbit/s, key frame every 4 s. A normal sub stream is H.264 at about 640x360. So decoding costs 4 to 9 times more than needed, and browsers cannot play it (B 3.4). Sampati never changes camera settings; Akshat may set the sub stream to H.264, 640x360 or 704x576, 5 to 10 fps on his own office cameras. For clients, the camera wizard (P3-01) shows this as a plain fix.
- Clocks: Entrance and Office floor read 1970 (reset, likely by a power cut, no NTP). The other three run 30 to 42 s behind this PC. So camera on-screen clocks and timestamps cannot be trusted; Sampati stamps frames with the box clock, and the catch-up clock correction (B 3.5 rule 8) is needed.
- Hikvision reports its zone as "CST+5:30:00" meaning UTC+5:30 (opposite of POSIX sign). The probe reads it that way.
- Cameras drop a stream when too many connections are open at once. Sampati opens one connection per camera stream and shares it (go2rtc later); probes must not run while recording.

## D21. Detector on this PC (P1-05)
- `onnxruntime-gpu[cuda,cudnn]==1.32.0` with `onnxruntime.preload_dlls()` on Windows; without it CUDA silently falls back to CPU. The detector checks the active provider and logs it.
- TF32 off on CUDA (scores drifted up to 0.2 with it on). Resize in float32 (uint8 resize shifted scores about 0.05).
- Rough time per 1080p frame including preprocessing: Nano 188 ms CPU, 52 ms CUDA; Small 374 ms CPU, 67 ms CUDA. Far over the 15 ms target. P1-11 splits decode, preprocessing and inference to find where the time goes.

## D22. Phase 1 accuracy counts people in the room only (P1-13, `docs/benchmarks/2026-12-18-gate-accuracy.md`)
- Ground truth counts people inside the watched room. People seen through glass in the next room are not counted, the same as they would sit outside every zone or inside an ignore area (R15) in real use. Agreed by Akshat on 2026-12-18.
- Result on the staged Office floor clip at the shipped defaults (2 checks a second, 3 s smoothing): 57 of 60 blocks right (95.0%), target 90%, PASS. At 5 checks a second and 2 s smoothing: 56 of 60 (93.3%). Counting people behind the glass too: 76.7%.
- The truth was counted by Claude from the frames (two Sonnet counts, every differing block and every picture that changed between runs rechecked by eye by Opus), not by hand as R16 says. Akshat handed this check to Claude on 2026-12-18 and accepts it as the Phase 1 evidence. The counts are committed in `tests/clips/gate_people/`. The pilot (PL-01) re-tests accuracy on real days.
- Misses to watch in later phases: small people far away (doorways) and people cut off at the frame edge.

## D23. Hardware: an NVIDIA graphics card is the standard box (P1-13, `docs/benchmarks/2026-12-18-detector.md`)
- Measured on this PC, RF-DETR Nano, median / p95 ms per check: NVIDIA RTX 3050 (CUDA) 38.9 / 47.6; Intel CPU through OpenVINO 95.5 / 126.6; plain CPU 164.1 / 188.9. The 15 ms target (blueprint 2.4) is missed everywhere; preprocessing alone is 21.5 ms.
- Cameras a box can watch, keeping the 40% spare from blueprint 2.4, at the default 2 checks a second: NVIDIA about 7; Intel OpenVINO about 3; plain CPU 1. At 5 checks a second: NVIDIA about 3.
- Decision (made by Claude on Akshat's behalf, 2026-12-18): every deployment box has an NVIDIA graphics card, RTX 3050 class or better. A box without one is allowed only for 1 to 3 cameras, and only after its own install benchmark passes the capacity check. The Intel mini PC in blueprint 2.4 is dropped until measured on its built-in graphics (not tested here).
- Default checks per second: 2. Danger zones ask for 5 through `zone.min_checks_per_second`. This answers SETTINGS.md open choice 1 and changes R9.
- Camera settings stay as they are (Akshat, 2026-12-18). A 640x360 H.264 sub stream would cut decoding and preprocessing but is not needed for this office.
- Admins tune speed with `camera.checks_per_second`, `camera.detection_stream` and `detect.model`, each with a help icon. The capacity check (P4-07) blocks a setup the box cannot keep up with.
- R17's agreed change: the NVIDIA standard box above, plus moving preprocessing onto the graphics card (P3-09) to raise the camera count. Batching only after that.

## D24. Phase 2 layout (decided by Claude on Akshat's behalf, 2026-12-18)
- One root `pyproject.toml`. New package `backend` (`backend/app/core`, `backend/app/modules/<name>/`). Backend packages go in a `backend` extra: `pip install -e ".[dev,backend]"`. No separate `backend/pyproject.toml`: one venv, one check run. The vision runtime stays free of FastAPI.
- Alembic lives in `backend/alembic` with `backend/alembic.ini`.
- Dev database: `infra/compose.dev.yml`, image `postgres:18.7`, port bound to `127.0.0.1:5433` only. Two roles: `sampati_owner` runs migrations and owns tables, `sampati_app` gets data rights only (and INSERT only on `audit_log`). Dev passwords are made by `tools/dev_env.py` into `local/dev.env` (git-ignored). `.env` is never read or written by tools.
- Tests that need the database use a throwaway database per test session on the dev server. If the server is down, those tests fail with the command to start it. They are never skipped silently.
- `tools/check.py` adds `backend` to mypy. `.importlinter` adds `backend` and a rule that `backend` never imports `vision` (both share `contracts`).
- Login: short access token (JWT, about 15 minutes) kept in memory by the screen; refresh token is a random value, stored hashed in `sessions`, sent as an httpOnly cookie.
- Live channel (P2-10): Server-Sent Events. One-way is all the screen needs, it passes through Caddy without extra setup and reconnects by itself. WebSocket rejected for now.
- Frontend uses pnpm. In development the Next dev server forwards `/api` to uvicorn on `127.0.0.1:8000`.

## D25. Settings registry and versions (P2-03, P2-06, 2026-12-18)
- Registry: `backend/app/core/registry.py` (checks) and `registry_defs.py` (the list). 42 keys: SETTINGS.md sections 1 to 5 and 12. Left out because they are zone or camera data, not scalar settings: `detect.ignore_areas`, `zone.working_hours`, `zone.colour`, `zone.name`. Labels and help in `backend/app/modules/settings/lang/en.json`.
- New key `access.token_minutes` (default 15, 5 to 60) for the login token; the old constant was 15 and `access.session_minutes` (30, idle sign-out) is a different thing. Lockout count and minutes, token and refresh lifetimes now come from the settings, read at site level by the access service. Before a site exists the product default applies.
- Draft-kind values are applied directly in Phase 2 (each change audited with old and new value). Draft, test and publish for them comes with P4-05.
- Permissions `settings.view` and `settings.edit` (migration 0004) go to Owner and Admin. Keys marked Owner in SETTINGS.md also need the Owner role. Risky keys need a reason. `settings.manage` from the first seed stays unused.
- Setting targets (camera, zone, rule id) are checked through the owning module's service, not by a foreign key. Zone and rule ids are stable keys (`zone_key`, `rule_key`) that stay the same across versions.
- Versions: `config_versions` (draft or published, one draft per site) hold `zones`, `zone_cameras` and `rules`. Published versions are read-only in the service and also by database triggers (migration 0005). A new draft starts empty; a draft made by a zone edit (P3-06) is a copy of the last published zones and rules; the full draft, test and undo flow comes with P4-05. File cameras only (`source_kind = file`); stored camera logins arrive with P3-02. The app role may now INSERT and UPDATE `sites`.

## D26. How vision writes to the database (P2-08 to P2-10, decided by Claude, 2026-12-18)
- Backend Alembic owns every migration. Tables that `vision` writes (`zone_samples`, `zone_state_periods`, `camera_health_periods`, `incidents`, `incident_media`, `vision_watermarks`, and inserts into `audit_log`) are defined once as SQLAlchemy Core `Table`s in `contracts/db/tables.py`. Backend ORM models map those same `Table`s (`__table__`), so there is one definition. A test compares them with the migrated database.
- `vision` reads the published setup (cameras, zones, zone_cameras, rules, config_versions, setting_values) read-only by reflecting the tables at start. It never imports `backend`, so it keeps running when the API is down (blueprint 3.1).
- Third database role `sampati_vision`: SELECT on setup tables, INSERT and UPDATE on the tables above, INSERT only on `audit_log`. Its dev password is added to `local/dev.env` by `tools/dev_env.py`.
- Incidents: one open incident per rule and subject, enforced by a partial unique index (status not resolved). Vision inserts with an idempotency key (`rule_key:version:subject:condition_since`) and ON CONFLICT DO NOTHING, so a restart never doubles an incident. Auto-resolve when the condition clears writes an audit row with actor `system:vision`.
- Live channel: database triggers (in a migration) send `pg_notify` on new or changed incidents, zone state periods and health periods. The API holds one LISTEN connection and fans out to Server-Sent Events clients (D24).
- A zone's state is trusted only while a covering camera is healthy and its watermark is newer than its read timeout plus the vision heartbeat (`VISION_HEARTBEAT_SECONDS` in `contracts/vision.py`, 10 s). When vision stops or crashes, zones turn Unknown instead of keeping a stale Empty (found in the P2-13 e2e run). A watermark more than 2 s ahead of the API clock (a clip replayed faster than real time) is not trusted either.
- `vision` has its own install extra (`.[vision]`: sqlalchemy and asyncpg only), so the vision runtime never pulls in FastAPI (D24).
- Snapshots: written under `local/media/<site>/<date>/`, path in `incident_media`. Head areas (top part of each person box) are blurred before saving (blueprint 1.2 rule 5).

## D27. Incidents API and live channel (P2-09, P2-10, 2026-12-18)
- New permissions `incidents.view` (Owner, Admin, Supervisor, Viewer) and `incidents.act` (Owner, Admin, Supervisor), migration 0006. Support has neither. The old `incidents.acknowledge` and `incidents.mark` stay in the seed, unused (like `settings.manage`).
- `Idempotency-Key` on acknowledge, resolve and mark: the key is saved in the audit row's `new_value`. A repeat with the same key on the same incident and action changes nothing and returns the incident as it is. The incident row is locked while it changes. Vision's own create key is `incidents.idempotency_key` (unique).
- `acknowledged_by`, `resolved_by`, `marked_by` hold the user name or `system:vision`, not a user id, so they survive user removal.
- Live events carry only `{kind, id, site_id}`; the screen fetches the detail. `id` is the incident id, the zone key (`zone_state`) or the camera id (`camera_health`). Events go to users of the one site (the oldest site, as everywhere today). The token is checked once when the stream opens; a stream is not cut when the token expires (to do with the login screen, P3).
- `zone_samples` has the primary key (site, zone, time) as its index; monthly partitions wait for real volume.
- `audit_log` is mapped onto the shared Core table with no schema change. Foreign keys to `sites` exist in the database, not in the Core tables.
- App role: SELECT on the event tables and UPDATE on `incidents`. Vision role: SELECT, INSERT, UPDATE on them, INSERT only on `audit_log`, SELECT on setup tables.

## Blueprint review (Phase 0 challenges, with fixes)
| B | Problem | Fix |
|---|---|---|
| 7.4 | Python 3.11 is impossible with current PyAV and numpy | D3: use 3.12 |
| 2 | "One code path" hides three installs that conflict | D5: three images |
| 2 | RF-DETR pulls PyTorch into the app | D4: export to ONNX, no torch at runtime |
| 2 | `trackers` pulls full opencv-python (GUI, its own FFmpeg) | Include it in the FFmpeg check (P1-12); try `opencv-python-headless` in the image |
| 2.4, 11 | Phase 1 speed is measured on an RTX 3050 but the pilot box is Intel graphics, so the gate proves nothing for the pilot | Also benchmark CPU and OpenVINO here; borrow an Intel mini PC before buying (SPEC Q4) |
| 2.4 | The sum counts detection only; decoding 8 streams also costs CPU | Benchmark measures decode too (P1-11) |
| 3.3 | Two cameras: what if one is offline? Not defined | SPEC A4: partly seen |
| 3.3, 4.3 | Zone min/max and rule values can contradict | SPEC A6: zone limits drive state, rules default to them |
| 4.3, 9.1 | Alerts go to "shift supervisor" and "plant manager", which are not login roles | SPEC A5: alert groups |
| 4.4 | No mechanism for "vision loads without restart" | D11: polling |
| 3.4 | Detection view has no path from vision to browser | SPEC A7 |
| 6.1, CLAUDE.md | Monthly partitions and insert-only grant need SQL; raw SQL is banned | Allow SQL inside migrations only (SPEC Q2) |
| 6.1 | `zone_samples` grows about 280,000 rows a day at 8 cameras and 4 zones each | Partitions plus a retention setting |
| 9 | Caddy HTTPS on a LAN shows certificate errors on every phone unless its root is installed | SPEC Q3 |
| 5.4, 10 | High severity "never grouped" vs outage "one summary" | SPEC Q5 |
| 4.3 | `longest_stay_in_zone` depends on tracker IDs, which switch under occlusion, so stays read short | Treat as approximate; test with real clips in P4 |
| 3.2 | Feet hidden behind machines move the foot point up the body into the wrong zone | Edge case test in P1-07; sample feet view in P3-06 |
| 4.3 | `line_crossings` needs a line, not a polygon | Zone type "line" in P4-02 |
| 10, 12.1, 9 | WhatsApp price, Claude prices and DPDP dates come from third-party pages | Not verified here; check official sources before quoting to a client |
| 11 | Phase 2 is large (database, login, audit, registry, rules, incidents, two screens) | Split into 13 tasks |

## Pending decisions (need Akshat, see SPEC section 4)
Raw SQL in migrations, HTTPS method, live channel WebSocket or SSE (decide in P2-10), outage summary for high severity.

## P2-07 rule schedules
Rule `schedule` accepts only `always` and `every_shift` for now, and the engine treats both as always. Real shift schedules arrive in P4-03; any other value is rejected at rule load.

## D28. Frontend scaffold (P2-11, 2026-12-18)
- npm versions in D1 checked again with `pnpm view`: all unchanged except TypeScript (see D1). Added, not listed in D1: @radix-ui/react-slot 1.5.4, @radix-ui/react-label 2.1.21, class-variance-authority 0.7.1, clsx 2.1.1, tailwind-merge 3.7.3 (shadcn base), eslint-config-next 16.5.3, @tailwindcss/postcss 4.3.5, @types/* (MIT or Apache-2.0 per npm).
- shadcn components (button, input, label, card) are written by hand in shadcn style with `components.json`; the CLI was not run (interactive).
- `tools/export_openapi.py` writes `frontend/openapi.json` from the app object; `pnpm gen:api` turns it into `src/lib/api-types.ts` (committed). Routes return `JSONResponse`, so the OpenAPI file has request bodies but no response schemas yet; `TokenReply` in `src/lib/api.ts` is written by hand to match backend `TokenOut` until responses are typed.
- Hex colours in code fail ESLint (`eslint-rules/no-hex-colour.mjs`, tested). Hex values live only in `globals.css` theme tokens.
- `tools/check.py` runs frontend lint, typecheck and test, and fails with a clear line when `frontend/node_modules` or pnpm is missing. Build is run by hand.
- Static export has no rewrites; the `/api` forward to uvicorn applies in `next dev` only. Production serves `out/` and `/api` through Caddy.

## D29. Browser test for the Phase 2 gate (P2-13, decided by Opus, 2026-12-19)
- One origin for local runs and e2e: with `SAMPATI_SERVE_UI=1` the FastAPI app serves the built UI (`frontend/out`) at `/` (`backend/app/core/static_ui.py`, mounted after the API routes so `/api/v1` wins; `/login`, `/today`, `/incidents`, `/settings` map to their exported pages; unknown paths get the exported 404 page). Off by default. Caddy replaces this at P7-01.
- Clip: `tools/make_e2e_clip.py` cuts about 07:50 to 09:30 of the git-ignored staged Office floor clip into `tests/clips/e2e_person_leaves.mp4` with no re-encoding (starts at the next keyframe). If the source is missing the setup fails and says how to record it.
- `tools/e2e_setup.py` makes a fresh database `sampati_e2e` on the dev server, migrates, seeds (`tools/seed_demo.py` now takes a clip path and rule seconds: rule people_in_zone lt 1 for 20 s), creates an Owner with a generated password written only to git-ignored `local/e2e.json`, plays the clip with `vision.service --once-file` and checks that exactly one incident exists.
- `frontend/playwright.config.ts` runs the setup and then uvicorn on port 8765 as its `webServer`. Run with `pnpm -C frontend e2e`. Not part of `tools/check.py` (about 40 s). Screenshot: `docs/benchmarks/phase2-today.png`.
- Added `@playwright/test` 1.66.1 (Apache-2.0, checked with `pnpm view`), dev only; chromium only.

## D30. Phase 3 design (decided by Opus, 2026-12-19)
- go2rtc is the only reader of each camera (cameras drop streams with many connections, see the Phase 1 note). vision, the buffer and the browser all read go2rtc on 127.0.0.1. The camera password lives in the database (encrypted) and in the generated, git-ignored `local/go2rtc.yaml`; vision never holds it.
- go2rtc listens on 127.0.0.1 only. The browser gets live video through the API, which checks login and permission. No port is opened to the network for go2rtc.
- Order: P3-02 (safe logins) before P3-01 (wizard), because the wizard stores logins.
- vision has no direct-camera path at all (P3-03): an enabled `rtsp` camera is read from `rtsp://{SAMPATI_VISION_GO2RTC_HOST}:{SAMPATI_VISION_GO2RTC_RTSP_PORT}/{camera id}` (defaults 127.0.0.1 and 8554, no login). Until go2rtc lands (P3-04) such a camera simply shows Unknown (no_frames).
- P3-02 choices: the vision role gets column-level SELECT on `cameras` (every column except `password_enc`), so vision must name its columns (`SetupReader` skips `password_enc`). New camera columns need a grant in their own migration. Password ciphertext reuses the `secret_store` AES-GCM key (`SAMPATI_KEY_FILE` or `~/.sampati/secret.key`). Audit rows for logins hold only `{"changed": [field names]}`. Imported cameras go into the first site, disabled.
- P3-01 choices: `cameras.view` (Owner, Admin, Supervisor, Viewer) and `cameras.edit` (Owner, Admin), migration 0008; Support has neither; `cameras.manage` stays in the seed, unused. A failed camera test is a normal reply (`ok: false` with a reason), not an HTTP error. The test picture is returned as base64 and never stored. The wizard needs a good test before it offers the privacy step; saving or switching on needs `privacy_confirmed: true` (422 otherwise) and writes a `camera.privacy_confirm` audit row. The probe is `backend/app/modules/cameras/probe.py` (PyAV, `camera.test_timeout_seconds`); tests swap `wizard.probe_fn` for a fake. Failure reasons come from the error type only, never its text. Not verified against a real camera (no login attempts were made).
- P3-03 choices: `vision/live_loop.py` ticks the runner every 1 s while no frame arrives (connecting, a read that never returns, waiting to reconnect), so zones go Unknown after the 3 s smoothing window and the camera after `health.no_frame_seconds` (10 s), well inside 15 s. A tick writes no watermark (watermarks keep the last real frame time) and never a count. Reconnect waits double from `camera.reconnect_first_wait_seconds` up to `camera.reconnect_max_wait_seconds`; the first frame resets them. Health thresholds come from the registry through `SetupReader` (camera overrides respected); vision reads them when it starts, so a change needs a restart (hot reload is P4-05). Warm-up guard (Opus, same day): the smoother gives no count until its samples cover a whole smoothing window without a gap, so after a start, a reconnect or a pause the zone stays Unknown for one window (3 s by default) instead of a brief false Empty while the tracker confirms people. Re-scored the Phase 1 clip: 56 of 60 (93.3%), PASS; block 000 is now Unknown (warm-up), the only change. `--once-file` leaves rtsp cameras out.

## D31. go2rtc binary and live video relay (P3-04, 2026-12-19)
- go2rtc 1.11.0, `local/bin/go2rtc.exe` (git-ignored), MIT licence, from the AlexxIT/go2rtc GitHub release, sha256 `581e7d4974df534c6412bde40b60feca5ac26f38a0491b5be879e8b680626668`.
- Config is generated, not hand written: API, RTSP and WebRTC all on 127.0.0.1 (checked with netstat: only those three TCP ports and WebRTC UDP, all on 127.0.0.1). Log level `error`; that go2rtc never prints a source address at that level is not verified, so `start.py` also drops its output.
- Relay: `WS /api/v1/cameras/{id}/live?token=` checks login and `cameras.view` before accepting, then passes go2rtc's MSE messages through unchanged. New package `websockets` 17.4 (BSD-3-Clause) is the WebSocket client and server layer. The browser plays H.265 only if it supports it; otherwise the tile asks for H.264 on the sub stream and no camera setting is changed.
- `GET /zones/states` now also returns each zone's `polygon` (0 to 1 fractions) and `camera_id`, so the Live screen can draw outlines.
- Not yet checked: one camera connection while vision, buffer and two browsers watch (needs real cameras; checked by hand later).

## D32. Local buffer (P3-08, 2026-12-19)
- `buffer/` is its own process (`python -m buffer.service`, fourth child of `tools/start.py`, also with `--no-vision`). It reads each enabled rtsp camera from go2rtc (no login), stream copy through PyAV, and uses the vision database role to read cameras (not passwords) and settings. It never imports `vision` or `backend` (import-linter contract); shared types are in `contracts/buffer.py`.
- Files are Matroska (`.mkv`), not MP4: a plain MP4 has no index until it is closed, so a crash or power cut leaves an unplayable file; MKV stays playable. Cut on the first key frame at or after 60 s.
- Settings (`buffer.enabled`, `buffer.keep_hours`, `buffer.min_free_disk_gb`) are added to the registry; reconnect waits and timeouts reuse the `camera.*` keys. The service re-reads settings every 30 s for pruning and the camera list; a running camera keeps the timeouts it started with.
- Pruning: age first, then oldest first while free disk is under the limit. The newest file of each camera is always kept (it may be open).
- Not verified with a real go2rtc stream yet.

## D33. Detection frames are the moving-box view (P3-05, 2026-12-20)
- Detection frames (the exact frame the model checked, boxes burnt in, heads blurred) are the view where boxes follow people. Live video stays outline-only (blueprint 3.4), because video and detection run on different paths and boxes on video would lag.
- Default for users with `cameras.detection_view` (Owner, Admin); Video is one click away. A frame older than the camera's read timeout plus the vision heartbeat is never shown: the tile says Can't see.
- Frames are small JPEGs in `local/detection/` (quality and width in the registry), written by vision through a temp file and rename; the API streams them as MJPEG when the file changes. No ids, names or per-person labels are drawn.


## D34. Scope change for the Panila Chemicals demo (2026-12-22)
Akshat allowed two zone-level measures that blueprint 1.3 had kept out: "no movement in zone" (count of
people in a zone who barely moved for a set time; no identity, no per-person score or history) and a
safety kit check marked Preview (admin types items; the zone counts people missing them). Per-worker
working or idle time stays out. Remote access goes through Tailscale with `tailscale serve` (HTTPS inside
the VPN only, never funnel, no router port): docs/REMOTE_ACCESS.md.


## D35. Zone colour follows its rules; new zones are Normal (P4-01, 2026-12-22)
- Vision tightens each zone's people needed and allowed with its `people_in_zone` rules before counting (`vision/zones/limits.py`): "more than 0" makes it a restricted zone (anyone inside is Over limit, red), "fewer than 1" makes it a staffed post (nobody is Empty, red). Conflicting rules keep the zone's own limits and log a warning. No new zone state.
- A new zone starts Normal (needed 0, no limit), so an empty office floor shows green, not red. The zone form has three type buttons (Normal, Restricted, Must be staffed) that only set the two numbers.

## D36. Publish, undo and hot reload (P4-05, 2026-12-22)
- Versions live in a `versions` module with no tables of its own (it calls the rules and zones services). Undo publishes a copy of an older version as a new number; it is refused while a draft is open. Discard deletes the draft rows. Publish refuses a rule pointing at a removed zone. `config_versions.note` added (migration 0011). Permission: existing `rules.manage` (Owner, Admin).
- Vision polls every `vision.config_poll_seconds` (registry, default 5; the `SAMPATI_VISION_POLL_SECONDS` env var is gone), loads the whole setup, checks every rule first, then swaps zones and rules in each camera. A failed version is logged, the old one keeps running and that number is not retried. Zones with an unchanged shape keep their counts. Not yet: telling the admin on screen that vision loaded it, and cameras switched on after start still need a restart.

## D37. People not moving in a zone (P4-08, 2026-12-22)
- Measure `people_still_in_zone`: how many tracked people in the zone stayed in about one spot. A track counts when it has been seen for a whole `still.window_seconds` (default 4, 2 to 600) and every foot point in that window lies within `still.move_limit` (default 0.05 of the picture height, 0.01 to 0.3; x is scaled by the picture shape) of the window's median point. The median keeps one jittery box from moving the reference. The owner sets the real wait as the rule time in seconds or minutes (template "No movement": more than 0 for 30 s, medium); the window is kept short so the total delay is about rule time plus 4 s.
- Privacy: only per-track foot points for one window, in memory; nothing per person is written. A track gone longer than `track.keep_lost_seconds` (default 2) is forgotten; a shorter gap keeps its history. A new or switched id starts empty, so an id switch can hide a still person for one window but never adds one.
- Unknown (no value) while the camera cannot see, for one window after it starts seeing again, and when the zone is Unknown. Never 0 by default. The defaults are a first guess, not measured on real cameras.
- New camera-level settings reach a running camera only after a vision restart (same as other camera settings).

## D38. Safety kit check, Preview (P4-09, 2026-12-22)
- Model pinned: Grounding DINO tiny, ONNX fp32 from `onnx-community/grounding-dino-tiny-ONNX` (Apache-2.0), revision in `local/models/grounding-dino-tiny/REVISION`, sha256 `267c8b00d269dc2dda0d8592812d3027abd5fb59f1cabf8e3d56f8fdf07f68ec` (refused if it differs). Text goes through our own BERT WordPiece (`vision/ppe/tokenizer.py`, no `tokenizers` or torch). Measured here: 0.5 to 1.9 s per call on the RTX 3050 next to live detection; first call about 16 s (load and hash). Accuracy on site cameras not measured, hence Preview.
- Items are admin data (`ppe_items`: name, detector words ending in full stops, body area head, torso, feet, hands or any, on or off; migration 0013, permission `ppe.manage` for Owner and Admin, five defaults seeded the first time a site opens the list, every change audited). Vision reads them on its config poll.
- Only zones named by a `people_missing_ppe` rule are checked. Every `ppe.check_seconds` (default 5, never under 15 s when the model fell back to the CPU) each such camera crops up to `ppe.max_people_per_check` people (largest first, feet in a watched zone) as padded squares, upscaled to 800, and runs the model in one shared worker thread (skip while busy; the live loop never waits). An item is present when a box scores at least `ppe.min_score` (default 0.30) with its centre on the item's body area (head top 35%, torso 20 to 70%, feet bottom 25%, hands and any the whole box).
- Missing only when missing in 2 of the last 3 checks of that track; memory per track only while it is in a watched zone, never stored. Output: per zone and item set, people missing at least one item. Unknown while the camera cannot see, before the first result, when the result is older than 3 check intervals, or when the model is not loaded. Never 0 by default.
- Rule: `RuleDef.items` (item ids, stored in the rule body, no migration); the backend requires at least one known item for this measure. Template "Safety kit": more than 0 for 10 s, high.
- Test now: `POST /ppe/test` writes a request row; vision takes one go2rtc picture, finds people, checks them and writes `local/ppe-test/<id>.jpg` (heads blurred, people numbered, tick or cross per item; newest 20 kept) and the result (numbers only) on the row. The backend serves the picture only from that folder.
- Detection view: a person in a kit-watched zone missing an item gets an orange box and "No helmet".
- After the first real run (a test took 37 s while the model loaded): vision loads and warms the model on its worker thread as soon as an item is switched on, logs when it picks up and finishes a test, and refuses a request older than 60 s; the screen keeps polling in a background tab and says "did not finish" after 60 s.
- Files the API serves are replaced with a few short retries (`vision/files.py`); on Windows a rename onto a file being read fails with WinError 5. A frame still locked is skipped, with at most one warning per camera a minute.

## D39. Telegram alerts (P5-02, 2026-12-22)
- Module `alerts`: table `alert_jobs` (migration 0014, unique per incident, channel, kind) so nothing goes out twice. A worker task in the API lifespan (not started when tests pass a throwaway database) runs every `alert.telegram_poll_seconds`: queues an "opened" job for each incident opened in the last `alert.telegram_max_age_minutes` (so a first start never replays old ones), queues a "closed" job when an incident is resolved and its opening message was sent, then sends due jobs.
- Every measure is sent: priority marker, rule name, one plain line in the Today screen's words, local time, link to `SAMPATI_PUBLIC_URL` + `/incidents/`. The blurred snapshot goes as a photo (only files inside the media folder); the job waits `alert.telegram_photo_wait_seconds` for it, and falls back to a text message if Telegram refuses the photo. Closing: "Cleared: rule (duration)".
- Failures retry with doubling waits (`alert.telegram_retry_wait_seconds`, cap 10 min) until the job is `alert.telegram_max_age_minutes` old, then it is marked failed. A network error stops the round so a dead internet link costs one timeout, not one per job. Each job is audited when queued and when it ends.
- Secrets: `SAMPATI_TELEGRAM_BOT_TOKEN` and `SAMPATI_TELEGRAM_CHAT_ID` (env or `local/dev.env`). The token is in the Telegram URL path, so `httpx` and `httpcore` loggers are set to WARNING, errors keep only the exception class and Telegram's own description (token masked), and the token never reaches the API, logs or tests. Switch: `alert.telegram_enabled`. The Telegram client verifies with the Windows certificate store (`ssl.create_default_context()`): the bundled certifi set failed here (CERTIFICATE_VERIFY_FAILED). Email and WhatsApp are not built.
- Changed 22 December 2026 (owner feedback, Telegram kept ringing): only new alerts are sent by default. `alert.telegram_send_cleared` (off) adds the short Cleared message. `tools/start.py --lan` sets `SAMPATI_PUBLIC_URL` to this PC's network address unless it is already set, so links open on a phone.

## D40. Count by feet or body, per zone (2026-12-22)
- `zone.count_by` (feet or body, default feet) and `zone.body_overlap` (default 0.3, 0.05 to 1), scope site, camera or zone, draft kind. Carried on `ZoneDef` (`count_by`, `body_overlap`), read in `vision/setup_reader.py` like `count.smoothing_seconds`.
- Body mode: a person counts when area(person box inside zone polygon) / area(box) is at least the overlap. Area is a Sutherland-Hodgman clip of the polygon against the box plus the shoelace formula (`vision/zones/geometry.py`, no new package). Computed only in body mode.
- One rule, `person_in_zone`, is used by counting, safety kit person selection and people not moving (body mode uses the latest box, feet mode the steady foot point). Ignore areas and the feet dots drawing still use the feet point.
- Changes reach vision within `vision.config_poll_seconds`, no restart (see D41). `count.state_hold_seconds` was missing from the keys vision reads, so only its default applied. It is now read.

## D41. Settings reach the cameras without a publish (2026-12-22)
- With instant save (no Publish button), a settings change alone must reach vision. The vision poll also reads a cheap settings stamp (count and newest `updated_at` of the setting rows it uses); when it changes, the setup is reloaded like a new version. A reset removes a row, so the count catches it.
- Zones, rules, smoothing, hold and counting mode were already swapped live. The "not moving" settings (`still.window_seconds`, `still.move_limit`) are now swapped per camera too (`CameraRunner.replace_still`, only when they changed). Checks per second and the model still need a camera restart (switch it off and on).
- Settings screen: "Per camera" tiles set checks per second and both "not moving" values per camera.

## D42. Rule time windows (P4-03, 2026-12-22)
- `RuleDef.window` (contracts): `days` 0 = Monday to 6 = Sunday (1 to 7, unique, stored sorted), `start` and `end` as "HH:MM" 24 h. `None` means always. The old `schedule` field stays for old saved rules ("always" and "every_shift" both mean always).
- An end at or before the start crosses midnight and belongs to the start day: Mon 22:00 to 06:00 is on until Tue 06:00, and Tue 23:00 is off unless Tuesday is picked. Start equal to end is a full 24 h from the start.
- Times are read in `sites.timezone` (vision `Setup.timezone`, read by `SetupReader.site_timezone`, default Asia/Kolkata). Pure `vision/rules/window.py::in_window(window, local_dt)`. An unknown zone name falls back to UTC with a warning.
- Outside the window the rule is off: the engine ends the episode (as if the condition became false) and lists the rule as cleared, so an open incident resolves the normal way. This applies even while the camera is Unknown, because the rule itself is off.
- The rule builder has "Always" or "Only at certain times" with day chips, quick picks (Every day, Mon to Sat, Weekend), start and end times and an "Ends next day" note. Holidays and named shifts are not built.
- "Exactly" (`Compare.EQ`) is offered only for 1 or more people; exactly 0 is refused in the rules service. Exactly 1 reads "Only one person in X. 1 person seen. Nobody should work here alone." in the app and on Telegram.

## D43. Permits to work on a zone (2026-12-22)
- Module `backend/app/modules/permits`, table `permits` (migration 0015): zone key (the `zones.zone_key` rules and vision use, so a permit survives zone versions), work (1 to 200 letters, no worker names), `issued_by` and `closed_by` are usernames like the audit log, `opened_at`, `valid_until` (required, at most `permits.max_hours`, default 8, 1 to 72), `closed_at`, `close_note`.
- Open means `closed_at` is empty and now is before `valid_until`, so expiry needs no job. One open permit per zone, checked in the service (409 with a plain message). Open and close need `zones.manage`; any signed-in user reads. Each open and close writes an audit entry in the same transaction.
- `RuleDef.permit`: "any" (default), "without" (alert only while no permit is open on the zone, for example a chemical store), "with" (only while one is open, for example a confined space with "exactly 1"). Permit rules must name a zone.
- Vision role has SELECT on `permits` only. `SetupReader.open_permit_zones(site_id, now)` runs at start and on every config poll (`vision.config_poll_seconds`) and is handed to each camera (`RuleEngine.set_open_permits`), no version reload. A rule whose permit condition is not met is off for that zone, with the same "condition ends" behaviour as D42. A permit change reaches the cameras within one poll.
- Permits screen: open a permit (zone, work, valid for 1, 2, 4, 8 h or until a time), open permits as cards with time left, recent ended ones in a table. The Zones list shows "Permit open".

## D44. Reports dashboard (2026-12-22)
- `GET /api/v1/insights?from=&to=&zone_key=&severity=` (module `backend/app/modules/insights`, read only, `incidents.view` like Today, so every role but Support). Dates are local days in `sites.timezone` (default Asia/Kolkata), turned into one UTC range so every query filters an indexed time column. Longest range is the setting `reports.max_days` (default 92, 1 to 366); longer or reversed ranges get a 400 with a plain message.
- Totals (alerts, by priority, acknowledged share, median minutes to acknowledge, false alarm share of marked alerts) also come for the same number of days just before, for the change shown on the tiles.
- Alert kind is derived in the service from measure, compare and threshold, the same way as `peopleTitle` in `frontend/src/features/today/format.ts` (someone entered, nobody there, too many, too few, exact count, not moving, safety kit, camera).
- Busy hours are the plain average of `zone_samples` per local hour. A null count (camera could not see) is left out, never a zero; the known share is returned. Samples are saved every 10 s and on each change, so busy minutes weigh slightly more (not corrected).
- State time and camera uptime clip periods to the range and end open periods at now. Time with no state record counts as Unknown. Cameras with no health period in the range are not listed.
- Zone-level only: no person, track or face data is read. Charts are hand-built HTML (no chart package); heat ramp tokens `--color-heat-1..5`. The filter lives in the URL (`?from=&to=&zone=&p=`), presets use the browser's local day.

## D45. Alert limits: repeats, clear-after, hourly caps, Telegram summary (P5-03, 2026-12-22)
- Found: "No movement on the office floor" opened a new incident every 10 minutes. The 600 s cooldown was the cadence, and one false check ended the episode, so a seated worker who moved for a moment reopened it.
- Engine (`vision/rules/engine.py`): once fired, an episode ends only after the condition has been false for `clear_after_seconds` (default setting `rules.clear_after_seconds` 60, 0 to 3600). Before firing, a false check still restarts the timer, and Unknown during a fired episode keeps it. A new episode inside `cooldown_seconds` (default setting `rules.cooldown_minutes` 30) or when `max_per_hour` new incidents of that rule and zone already opened in the last rolling hour is a repeat: `Firing.repeat`, no new incident, no snapshot; vision adds 1 to `incidents.repeats` and sets `last_repeat_at` on the newest incident of that rule and zone, with an `incident.repeat` audit row (migration 0016). The cap is per rule and zone, because the engine keeps state per rule and zone.
- Rule fields `cooldown_seconds`, `clear_after_seconds`, `max_per_hour` are optional; None means the setting (filled in by `vision/rules/defaults.py` when the setup is read, so a setting change applies without a publish) or no cap. Rules saved before keep their stored cooldown (often 600 s); change it on the rule to use the default.
- Telegram (`alerts/service.py`): a new-alert job is `held` when `alert.telegram_max_per_hour` (10) new-alert messages went out in the last hour, unless it is high priority and `alert.telegram_high_always` (on). Once the oldest held job is `alert.telegram_summary_minutes` (60) old, one message lists them by headline ("Held back 7 alerts in the last hour: ... ×5, ... ×2. Open Sampati to see them.") with the Alerts link, and they become `summarized`. A repeat never makes a job. Escalation (`actions`) is still open.

## D46. How still counts, per rule (2026-12-22)
- A `people_still_in_zone` rule may carry `still: {window_seconds, move_limit}`; None means the camera's values (`still.*` settings). The backend checks them against the `still.*` setting limits. Vision keeps one watcher for the camera and one per distinct rule pair (`StillSet` in `vision/measures/still_watch.py`); the rule's measure reads its own counts (`MeasureInput.rule_still_counts`). Only zone counts leave a watcher, as before (D34).
- Presets, defined once in `frontend/src/features/rules/limits.ts`: Strict 10 s and 0.03 (fewer alerts), Normal 4 s and 0.05 (same as the defaults), Loose 3 s and 0.08 (more alerts), or Custom. The per-camera still fields left the Settings camera tiles; the site values stay in Settings under Expert. Camera-level values saved earlier still apply.

## D47. Zone purposes and Ignore areas (2026-12-22)
- A zone has one purpose, kept in the existing zone-level setting `zone.type` (no migration): `watch` (default, just count), `restricted` (nobody allowed), `staffed` (at least N, default 1), `keep_clear` (people may pass, not stand), `no_lone` (nobody works alone), `capacity` (at most N), `ignore` (not my area). Values from before (`headcount`, `danger`, `post`, `line`) are read as watch, restricted, staffed, watch (`contracts.vision.read_purpose`); the live database had no `zone.type` rows on 22 December 2026, so no rows were changed. A zone with no purpose stored is read from its limits (max 0 restricted, min 1 or more staffed, a max capacity, else watch), so old zones keep their meaning.
- The purpose sets the zone's people needed and allowed when saved (`purpose_limits`: restricted 0/0, staffed N/none, capacity 0/N, others 0/none); the columns stay. The API takes `purpose` and `people` on POST and PATCH; min and max as before still work when no purpose is sent. Purpose changes go through the settings service, so they are audited, reach the cameras within a poll without a publish, and are undone by the version Undo: each version's zone rows note the purpose (`zones.purpose`, migration 0018) and a restore writes it back to `zone.type` (discarding a draft does not). Rules still tighten the colours (D35, `apply_rule_limits`).
- `ignore` areas: vision drops every tracked person inside one (by that area's own `count_by` and body share) right after tracking, before zone counts, not moving, safety kit, foot dots and the detection view (`vision/pipeline.py`, `split_ignored`, `drop_ignored_tracks`). They get no counter, no state and no samples, and rules on them are dropped. The zones API returns `purpose`; `zones.service.visible_for_version` leaves them out (Today and Reports use it); other zone lists and pickers filter on `purpose == "ignore"`. Drawn hatched grey.
- Starting alerts made by "Also alert me" (same draft, one publish and one Undo with the zone): restricted more than 0 for 5 s high; staffed fewer than N for 5 min medium; keep clear more than 0 for 2 min medium ("standing" means present that long); no working alone exactly 1 for 2 min high; capacity more than N for 1 min medium. Watch and Ignore make none. A keep clear rule "more than 0" also turns the zone red when someone is there, as rules win.
- History: `GET /api/v1/zones/{zone_key}/typical?days=7` (1 to 31): middle (p50), 90th and highest count from `zone_samples`, only in clock hours when anyone was seen, unknown counts left out, and the known share of all samples. A suggestion shows only when the known share is at least `zone.typical_min_known_share` (0.5). Capacity offers highest + 1, staffed offers the middle value.

## D48. Training pictures for the safety kit (2026-12-22)
- Owner decisions given in chat on 22 December 2026: (a) for training pictures only, Sampati may keep unblurred person cut-outs, on this PC only, visible only to the Owner role, deleted by themselves after `training.keep_days` (default 30, 1 to 90), and every view and export is written to the audit log. Everything else stays blurred as before. No face recognition, no identity, no names, no per-person scores. (b) Downloading PyTorch to try real training is approved, in a separate environment only.
- Permission `training.manage`, Owner only (migration 0017). Module `backend/app/modules/training`: tables `training_collections` (camera and window, or no camera for uploads), `training_samples` (collection, camera, time, relative path, box, zone key, source), `training_labels` (sample, kit item, yes, no or unsure, marked by, marked at; one per sample and item), `training_checks` (accuracy requests). Vision role: SELECT on collections and labels, SELECT and INSERT on samples, SELECT and UPDATE on checks.
- Collecting: vision's training poll (every `vision.config_poll_seconds`) reads open camera collections; during the window each camera saves, every `every_seconds` (default `training.every_seconds`, 30), up to `training.max_people_per_picture` (4) people, largest first, as the same padded square the kit check uses (not blurred, not upscaled) to `local/training/<collection id>/<sample id>.jpg` (`SAMPATI_TRAINING_DIR` overrides), until `max_pictures` (at most `training.max_pictures`, 500). JPEG writes run on one worker thread; rows are written on the next poll. Past footage cannot be collected (no recorder access, blueprint rule), said on screen.
- Upload: `POST /training/collections/{id}/pictures` takes one JPEG or PNG as the raw body (no form fields, so no new package), up to `training.upload_max_mb` (10), into a collection without a camera. The whole picture is the person box.
- Pictures are served only by `GET /training/samples/{id}/picture` with `Cache-Control: no-store`; each view is audited. Paths are never logged.
- Check: `POST /training/checks` writes a pending row; vision runs the kit model on every marked picture (Yes or No, Can't tell left out) on the kit worker thread, takes per item the best score on its body area, and scores levels 0.05 to 0.95 in steps of 0.05. On screen: right %, Missed (said missing when worn), Wrongly seen (said worn when missing), best level per item (most right, ties to the higher level). The ppe module has only the site level `ppe.min_score`, no per-item threshold, so "Use the best level" sets that one value to the best single level over all items, through the settings service (audited), and the screen says so.
- Export `GET /training/export[?collection_id=]`, audited: `images/<sample id>.<jpg|png>`, `labels.json` (`format` "sampati-training-1", `exported_at`, `items` [id, name, body_area], `samples` [id, file, collection_id, taken_at, source, zone_key, box {cut, frame} as fractions, labels {item id: yes|no|unsure}]) and `coco.json` (COCO-style per-image classification: `images` [id, file_name, width, height], `categories` one per item, `annotations` one per mark with `bbox` [x, y, w, h] of the person in pixels and `attributes` {"worn": value}).
- Cleanup: the API runs `TrainingCleanup` at start and every hour (like the alert worker): samples older than `training.keep_days` lose their files, then their rows (marks cascade), with one audit entry per run that deleted anything.
- Training trial: `tools/train_kit.py` in `local/train-venv` (git-ignored, torch never in pyproject). One MobileNetV3-Small per item on the item's body area band (vision/ppe AREA_BANDS), random weights because the licence of the torchvision ImageNet weights is not stated clearly; held-out quarter fixed by a hash of the sample id; `--baseline` in the main venv measures the current model on the same held-out pictures; ONNX to `local/models/kit-<item>.onnx`. Not wired into live vision.
- Trial environment checked on 22 December 2026: RTX 3050 6 GB, driver CUDA 13.4; torch 2.14.1+cu132 (licence metadata: Apache-2.0, BSD-2/3-Clause, BSL-1.0, MIT) and torchvision 0.29.1+cu132 (BSD) from download.pytorch.org/whl/cu132, sha256 checked against the index; onnx 1.24.0, onnxscript 0.7.2. torch 2.16.0 has no matching torchvision on that index yet. Smoke run (`--smoke`, 80 made-up pictures): CUDA used, 62 s, peak GPU 122 MB, ONNX written; only 42% right on 19 held-out pictures, so random weights with 8 epochs learn little from small sets. Proposal: collect and mark at least a few hundred pictures per item, compare with `--baseline` before any use, and decide on pretrained weights only after their licence is confirmed.

## D49. On-screen confirm that cameras use a save (P4-05, 2026-12-23)

- Reuses `vision_status` (migration 0012, written by vision after each load) and `GET /api/v1/versions/vision`; no new table or migration. The reply now carries `wait_seconds` (setting `versions.camera_wait_seconds`, default 30), after which the screen warns that Sampati vision may not be running.

## D50. Removing a camera is a soft delete (2026-12-23)

- Published versions lock their camera links (triggers, migration 0005), so the row cannot be deleted. `DELETE /api/v1/cameras/{id}` switches the camera off and sets `deleted_at` and `deleted_by` (migration 0019); it is then hidden from lists, pickers, vision and camera uptime. History stays.
- Refused (409) while the draft or published version has a zone on it.
- The name stays taken, so `tools/seed_demo.py` (run at every start) does not add the demo camera again.

## D51. Zones are areas; meaning lives in rules (2026-12-23)

- Owner decision given in chat on 23 December 2026: a zone is only an area. What should happen there (nobody allowed, must be staffed, keep clear, no working alone, too many people, no movement, safety kit) is said by rules, and a zone may have many. Supersedes the purposes of D47; Ignore stays as an area option ("people here are never counted"), and vision drops ignored people exactly as in D47.
- `zone.type` keeps only `watch` (default) and `ignore` (`contracts.vision.ZoneKind`, `read_kind`). Migration 0020 changed every zone-level value other than `ignore` to `watch`. Migrations in this repo write no audit rows, so that change is recorded here instead. Downgrade leaves the values (the old purposes cannot be told apart).
- A zone has no limits of its own: new zones save min 0 and max none, the API no longer takes or returns min, max, purpose or people (it takes and returns `ignored`), and vision builds every zone with no limits before its people rules set them (`contracts.rules.zone_limits`, used by vision's `apply_rule_limits` and by Today). A zone without rules can never be Short or Over: screens show its count ("3 people") or "Watching" in a neutral colour.
- Undo still puts `zone.type` back from the version rows (`zones.purpose`, now read as watch or ignore). See changes shows `ignored` instead of min and max.
- On the picture every area is drawn in one neutral colour (`forest`); an area with a rule "more than 0 people" gets the red outline; ignored areas are hatched grey. After a new watched area is saved, one quiet notice offers "Add a rule for this zone".
- Rule starting points: Nobody allowed (more than 0 for 5 s, high; 1 s since D71), Must be staffed (fewer than 1 for 5 min, medium), Keep clear (more than 0 for 2 min, medium), No working alone (exactly 1 for 2 min, high), Too many people (more than N, the number is asked for), No movement, Safety kit.
- Removed as dead code: the purpose cards, "Also alert me", purpose limits, `GET /zones/{key}/typical` and the setting `zone.typical_min_known_share`.
- Zones on 23 December 2026 whose old purpose had no matching people rule: Working (staffed, 2 to 5 people) and Office floor (staffed, at least 1). Both only have a "No movement" rule; the owner can add "Must be staffed" or "Too many people" rules for them.

## D52. A safety kit rule has one meaning; themed checkboxes (2026-12-23)

- A `people_missing_ppe` rule always means "anyone in the zone is missing a ticked item": the rule panel hides the comparison and number and saves `gt 0`, starts at 30 s, and needs at least one ticked item. The API refuses any other comparison or number for this measure with a plain 422. Rules saved before (for example "fewer than 3 for 3 min", which never fires as meant) keep working as saved until they are opened and saved again, which turns them into "more than 0".
- Checkboxes use `src/components/ui/checkbox.tsx`: a real input kept for keyboards and screen readers with a drawn box (`Checkbox`, optional `disabledReason` shown as text and title) and pills with a check mark for picking kit items (`CheckChip`).

## D53. Catch-up in two passes (P5-06, P5-07, 2026-12-24)

- Why: the owner runs the PC only in office hours; cameras and recorder run all day and night. The PC being off stops the local buffer too, so the recorder is the only source for the night.
- Measured on 25 one-minute clips of the five office cameras (23 December 2026, 17:25 to 20:26), against live checking (2 a second with the tracker): one key frame every 4 s through the live tracker lost people (one full walk-through, and one person in view for 40 s), because the tracker confirms a person only after two pictures close together. Asking only "is anyone there?" (score 0.5) flagged 16 of 16 clips with people. 5 of 38 tracks fell between key frames, each under 4 s, all in flagged clips. This replaces "1 check a second on key frames" of D13.
- So: a scout looks at key frames only; `recovery.margin_seconds` (30) around every person is then checked by the live runner at the live rate. Between two empty key frames at most 10 s apart the area counts as empty. Any larger hole, no video, or a camera that cannot see is Unknown. Cost on this PC: scout about 1.3 s, close look about 14 s, per minute of video.
- Compared on 17 minutes of real buffer video from four cameras (`someone` and `nobody` rules): the same 11 alerts, starting within 2 s and ending within 1 s of the live ones. Small sample.
- Limits: a person in view for under 4 s, with nobody else seen within 30 s, can be missed. Safety kit rules are not checked on old video.
- Restart in the middle (changed 24 December 2026, first real run): progress is saved after every piece (at most 5 minutes of video) with the rule timers and the alerts still going on (`catchup_jobs.resume`, migration 0024). Before, it was saved only when no rule was going on, so the owner's rule "at least 2 people", true all night, would have kept a whole camera unsaved. On carrying on, the 2 minutes before are watched again only to fill tracks and counts. A rule changed since then ends its alert at that point as not known. Tested: cut off after every piece gives the same alerts, times and periods as never cut off. Repeats of an alert already saved are now counted too.
- An alert that opens in skimmed time (an empty post) gets the nearest key frame as its picture, at most 10 s away, blurred like any other.
- Recorder: ONVIF Streaming Specification 18.06, 6.5: servers shall support `Rate-Control: no` (as fast as the connection carries it) and `Frames: intra`, and 6.3 gives each picture its UTC time. FFmpeg cannot send these, so `vision/recorder` is a small RTSP client. The playback address (`/Streaming/tracks/<channel>01`), ISAPI search and channel list are Hikvision's.
- Measured on the office recorder (Prama PT-NR2A08-Q2, V4.30.216, 24 December 2026): all five cameras recorded 24 of 24 hours, main stream only, H.265 1080p, key frame every 4 s. It writes local time with a "Z" in search and playback addresses, so its own time zone is read first (`/System/time`); its clock is within about 1 s of this PC. `Scale: 16` gives 15 to 16 times real time and is the fastest it takes; `Rate-Control: no` only 7 to 8, `Frames: intra` is ignored. One fast playback at a time (453 otherwise). It drops data when read slowly, so a span is read whole before decoding and picked up again where it stopped. After the last picture it stays silent.
- Speed there: skimming 12 to 13 times real time, most of it waiting for the recorder; a close look takes about 50 to 60 s per minute of video with rests (145 s and 175 s for 3 busy minutes; about 290 s when the PC was loaded with other work, so slower than real time). 15 hours of five quiet cameras is therefore about 6 hours at the least (calculated, not run).
- Speed in the first real run (24 December 2026, next to five live cameras): an empty 5 minute piece took 64 s, then 30 s (10 times real time) after three changes. The close look reuses the pictures the scout already received (at 16x the recorder sends all of them) instead of a second playback; the next piece is read ahead while one is checked; the picture health check averages rows before turning them into float (38 to 52 ms, now about 5 ms a picture, same values within 0.0001 of 255; the live cameras gain too). Of the 30 s, about 24 s is waiting for the recorder. A quiet 15 hour night of five cameras is therefore about 7.5 hours (calculated). This replaces the 6 hours above. Busy hours are slower and not measured yet.
- Downloading the files instead (`/ISAPI/ContentMgmt/download`, tried 24 December 2026, not built): the recorder allows it and the file opens here (MPEG-PS, H.265 1080p), but it came at 2.9 MB/s alone, about 12 times real time, so no faster than playback. Two at once, or one next to a playback, shared about the same total (3 to 3.6 MB/s). The PC was on 802.11n Wi-Fi with a reported link of 39 Mbit/s, so the network is the likely limit (not proven). Measure again on a cable before building anything.
- Compared on the same 3 minutes of two cameras, recorder against local buffer: the same two alerts, starting at the same second and 6 s apart. The ends differ because the buffer stopped when Sampati was closed.
- A buffer file cut off by a stop has no length and a wrong write time: its length is counted from its pictures and its start is when it was made. Before, it was taken as a full minute, which gave wrong times and hid the recorder's video.
- Retries: no answer or busy waits 10 minutes and tries again; a request the recorder refuses three times ends that job as failed.
- Login: a view-only recorder user in `local/dev.env`. A refused login stops the catch-up at once, so the account is not locked. No camera login is ever tried on the recorder.
- Saving: gaps are written as Unknown before any live frame (before this, the last state seemed to last through the gap). Results of a job are saved with its progress in one transaction (`catchup_jobs`, migration 0023). Late alerts are saved already resolved, with `incidents.found_late`; the live watermark and open alerts are not touched.
- Telegram: late alerts never go out as live. Each high priority one is sent by itself, marked as found later, as soon as it is over and its piece is saved, up to the hourly cap (D17). When all jobs are over, one summary (15 named, high first). "Nothing was found" is sent only after an hour or more off.

## D54. Adding cameras on an unknown network (2026-12-24)

- Why: the owner will try Sampati at another place as a first-time user. Before this, a person had to know each camera's address and stream path.
- Search (`POST /cameras/find`, `cameras.edit`): a WS-Discovery question on each of this PC's networks, together with a look at which addresses of the same /24 answer on port 554. Runs only on a click, sends no login. On the office network (24 December 2026) it found all five cameras and the recorder; the recorder answers only on the port, not to the question.
- Empty stream path: the usual paths are tried in turn, then the camera is asked over ONVIF (its own clock is used for the login stamp, since camera clocks are often wrong). A refused login stops at once; a silent camera is waited for once. Sources of the paths: Hikvision family measured here; TP-Link FAQ 4465/2680; Uniview "How to Get a Uniview Camera's RTSP Stream" (2023); Reolink support "Introduction to RTSP"; Dahua from third-party guides only. Not tried on real cameras of these makes. ONVIF and the usual path were both checked on an office camera.
- Seen on the office cameras: they give a picture for any path, so "a picture came" does not prove the path is the light stream.
- A pasted address (`rtsp://user:pass@host:port/path`, or a web page address) is taken apart; typed fields win. An address that is not one is refused with a plain sentence.
- "Not on the same network" is said only when the camera is silent, its address is private, and it is outside the /24 of every network of this PC.
- Saving an edit now reaches go2rtc at once (it used to need a restart).
- A camera watched through the recorder (same address as `SAMPATI_RECORDER_HOST`) gets its playback channel from its live path, since the recorder's camera list holds other addresses.
- Start: `tools/start.py` checks for the detector and a busy port first, asks for the first Owner in the same window, and `--no-demo` makes an empty site (without one no screen worked). The demo is not added to a site that was started empty.
- Not built: recorder playback for makes outside the Hikvision family, several channels of one recorder in one step, cameras on another subnet or port in the search, HTTP digest login for ONVIF, IPv6.

## D55. Colours follow the website (2026-12-24)

- Why: the product and the website looked like two companies. The website moved to midnight blue-black with one sky-blue accent.
- Tokens in `frontend/src/app/globals.css`: ink, nav and primary buttons `#0B1426` (active nav and hover `#16223B`), page `#F3F5F9`, lines `#E2E7EF` and `#C6CEDC`, soft text `#55627A`. The accent on dark is sky blue `#6EA8FF` (`nav-accent`). On light backgrounds and for the keyboard focus ring it is cobalt `#2F6BFF` (`cobalt`). The Reports bars use one blue family from `#E9EFFF` to `#2456C9`.
- Status colours (ok, short, bad, unknown) are unchanged, since they carry meaning. There is no yellow in the brand any more.
- The logo dot is sky blue on dark and cobalt on light (`Brand onLight`). `icon.svg` and `apple-icon.png` match the website's.
- `docs/ui-reference.html` still shows the old green palette. It is a layout reference only. The tokens in `globals.css` win.

## D56. Rules can be switched off and show what they are doing (2026-12-25)

- Why: the owner could not tell which rules were watching, and could only delete a rule to stop it.
- `enabled` lives in the rule body (no migration). Rules saved earlier are on. A change goes through the draft and publish path like any other, with an audit entry and Undo.
- An off rule is treated by vision like a rule outside its hours (its open alert ends the normal way) and gives its zone no limits on Live and Today. Editing an off rule leaves it off (`RuleIn.enabled` None keeps it).
- `GET /api/v1/today/rules` gives one state per published rule, in this order: off, outside_hours, permit_open or no_permit, alerting, cannot_see, watching. A rule is never "watching" when its camera cannot be seen. `in_window` moved to `contracts/rules.py` so screen and vision use the same check.
- The Rules list has the state, a switch, Delete, and an All, On, Off filter. Restart needed: vision older than this cannot read a rule saved with `enabled`.

## D57. Camera check, and camera alerts named after the camera (2026-12-25)

- Why: a camera that stops must never look like "all quiet", and vision could already alert on it, but no screen could turn it on.
- The Rules screen has a "Camera check" card: one `camera_health` rule (below 1 for 60 s, high) over all switched-on cameras, with switch, delete and "Include all cameras" when a new one is added.
- `IncidentOut.subject_name` carries the camera's name for camera alerts, which had shown "A zone".
- Use case order and phases: `docs/USE_CASES.md`.

## D58. Vehicles and animals (2026-12-25)

- Why: the owner asked for the website use cases in order; phase 2 needs vehicles and animals, which the COCO-trained RF-DETR already outputs.
- New zone measures `vehicles_in_zone`, `animals_in_zone`, `people_near_vehicle`. Same model run as people; extra classes are read only when a camera has such a rule.
- Things are kept apart from people (`Thing`, not `Detection`), so a vehicle is never counted, tracked or blurred as a person.
- A driver (90% inside the vehicle box, feet above its lower quarter) is not "near" it; motorcycles cannot endanger. Smoothed like people counts; only a zone's first camera counts; Unknown is never 0. Catch-up looks closely where a vehicle or animal shows if a rule needs it.
- Proposed limit of proof: class numbers match the rfdetr class list; first check on 6 stock photos: cows and dog 3/3; trucks weak (Nano missed a painted truck Small found at 0.52; both missed a loaded flatbed, scores about 0.3). Threshold left unchanged: two photos are too few to tune on. Not verified on site cameras.
- The camera alert moved from Rules to Settings as one switch, with no delete (changes D57).

## D59. "How sure" and "smallest person" reach the detector (2026-12-25)

- Why: `detect.min_confidence` and `detect.min_person_height` were on the Settings screen but nothing read them. The model used its own 0.5 and 0.03.
- The shared model now reports people down to the lowest allowed values (0.10, 0.01). Each camera filters with its own (camera value, then site, then default), and a change applies on the next config poll.
- Live behaviour changes on a site that never set them: 0.5 to 0.40 and 0.03 to 0.04, the values the screen already states. A new track still needs the tracker's own 0.7, so the lower value mostly helps keep people already followed.
- Vehicles and animals keep 0.5 and 0.03.
- Zone values of `detect.min_confidence` are still not applied by vision.
- The limits decide who is counted, never who is blurred. Alert pictures (catch-up ones too), picture strips, the Detection view and the safety kit test blur every person the model reports, down to the lowest values the settings allow (0.10 sure, 0.01 of picture height). Frames of a camera that cannot see are searched for heads too. Those people are not counted, tracked or alerted on. A wrong low guess blurs a patch with no person in it. Training pictures stay unblurred (D48).

## D60. Head blur switch, and camera fault pictures (2026-12-25)

- The safety kit check reads the camera frame in memory, before any blur, so blur never affects it. Blur does hide the helmet from a person looking at the saved picture.
- `privacy.head_blur` (already read by vision) is now on the Settings screen: site or camera, Owner only, a reason is needed, default on. It applies without a restart to alert pictures, strips, the Detection view and the kit test picture.
- Camera fault alert pictures are now blurred too. The model still looks at the frame to find heads; on a dark or smeared picture it may miss a person.

## D61. Languages (2026-12-25)

- One language per site, `look.language` (English, Hindi, Gujarati, Marathi, Bengali, Tamil, Telugu, Kannada, Malayalam, Punjabi, Odia and Assamese), chosen with buttons at the top of Settings. It changes the screens and the Telegram alerts. A choice per person is not built.
- The sign in page asks `GET /api/v1/settings/public/language`, which needs no sign in and tells only the language code. Screens ask again every minute.
- Screen text: `frontend/src/lang/<code>.json`; a missing line reads in English. Alert text: `backend/app/modules/alerts/lang/<code>.json`. A new language is one file in each plus its code in `LANGUAGES` and the registry; `backend/tests/test_languages.py` fails if a file or a `{placeholder}` is missing. Urdu is not included because it reads right to left and the screens are not laid out for that.
- Every language covers every screen since D64. Still English everywhere: the words drawn on Detection view pictures, field checks made by the request validator, and any server message not in `frontend/src/lang/server-<code>.json` (matched on the English text).
- Rule, zone and camera names are what people typed, and are not translated.
- Screens read text with `t()`, `tf()` or, for a key built from a server value, `known()`, always inside a function. Lint refuses importing a language file elsewhere or calling these while a file loads, as both leave English on screen (2026-12-28). Failure messages that `vision` stores go through `serverText()` too, and a test fails if one is not in the Hindi and Gujarati files.
- The translations are machine drafted. A native reader must check them before a client sees them (blueprint 238).

## D62. Sampati starts and restarts by itself (B-03, 2026-12-25)

- Why: after a power cut Sampati stayed off until someone started it, and one part stopping closed all of it.
- `tools/supervisor.py`: each part (web server, go2rtc, vision, local recorder) is started again on its own after 2 s, doubling to 60 s, and back to 2 s after a steady minute. A Windows job object ends the parts when `start.py` ends, even if it is killed, so none is left running with nobody in charge. A lock file allows one copy per folder.
- `tools/windows_tasks.py`: two tasks of the signed-in user, no administrator rights: at sign-in, and a look every 5 minutes. No time limit (Windows' default ends a task after 72 hours), allowed on battery, normal priority (the default is lower).
- `tools/autostart.py`: no window, starts Docker Desktop if needed, retries after 10 s doubling to 5 minutes, log in `local/logs/sampati.log` (5 MB, 5 old files kept).
- Stopping on purpose writes `local/stopped-by-user`. While it exists nothing starts Sampati, until it is started from the menu or Windows is signed in to again.
- Tried on real Windows tasks in a throwaway folder with stand-in parts: start, one part killed, everything killed, stop on purpose. NOT tried: the real app through these tasks, a real sign-in, a PC restart, a power cut.
- Limits: Docker Desktop needs a signed-in user, so a PC nobody visits also needs automatic Windows sign-in (the owner's decision) and the BIOS power setting. A part that hangs without stopping is not noticed. Nobody is told from outside when the whole PC is off.

## D63. WhatsApp alerts beside Telegram (P5-02, 2026-12-28)

- Official WhatsApp Business Cloud API only (`graph.facebook.com`, v27.0, checked in Meta's changelog on 28 December 2026). An alert starts the conversation, so Meta accepts it only as an approved template: an image header and a body with two values (headline; details, time and link on one line). The template text is in START_HERE section 5.
- Locked until ready: with the token, the phone number id or a properly written number missing, the switch is disabled, the server refuses to turn it on, and the worker sends nothing even if it was on before. Numbers must have + and the country code; one bad number locks the app, so an alert cannot go to a stranger.
- `alert.telegram_enabled` and `alert.whatsapp_enabled` are separate switches: one, both or none. The other `alert.telegram_*` limits hold for both; the keys keep their old names so saved values stay.
- Each WhatsApp number is its own channel (`alert_jobs.channel` = `whatsapp:` and 8 hex digits of a hash), with its own retries and hourly limit. Phone numbers are not stored in jobs or the change log. A failing channel does not hold up the others.
- Turning an app on never sends alerts from before that moment.
- The catch-up summary counts as told when at least one channel took it. A channel that was down then does not get it again.
- `GET /api/v1/alert-apps` tells which lines are missing by name only; `POST /api/v1/alert-apps/{app}/test` sends a test and returns the app's reason, without the token or number.
- Limits: Meta answering "accepted" is not proof of delivery. Delivery failures come by webhook, which would need a door open to the internet, so Sampati does not see them. Not tried with a real account yet.

## D64. Every screen in every language, the name too, and Settings tabs (2026-12-28)

- All eleven Indian languages now have every line of the screens, settings, alerts and server messages. `backend/tests/test_languages.py` fails if a line, a placeholder or the script is wrong, so a new English line needs all twelve.
- The name is written in each script (सम्पाति, સંપાતિ, ಸಂಪಾತಿ and so on), as the vulture of the Ramayana is spelled in that language, not as the word for wealth. The logo mark and file names stay the same.
- The Changes log words field names, setting names and stored values. Names and notes that people typed stay as typed. The five safety kit items every site starts with show a translated name; the stored name and the model's search words stay English.
- Dates use month and day names from the language files, because browsers have none for Odia and Assamese.
- Settings shows one tab at a time (`/settings?tab=alerts`). Search and "Only changed" look through all tabs.

## D65. Camera alerts only when the camera really cannot see (2026-12-28)

- Found: all five "Camera stopped" alerts sent so far (three on 25 December, two on 28 December) came from cameras that were sending good video. None was a lost stream, a restart or a duplicate; the shorter stream drops never reached the rule's 60 s.
- "Frozen" (two alerts, Office floor, 26 December 14:47 and 15:30, sent two days later by the catch-up): the scout looks only at key frames, 4 s apart. In a still, empty room these differ by about 0.3 grey levels, under the 0.5 limit, so the room looked frozen. All 197 "frozen" spells on record were in catch-up, none live. Now the scout never decides this: a key frame that looks frozen gets a close look at the live rate, which decides. Cost: still, empty hours take longer to check.
- "Moved" (three alerts, Street side 18:18, Meeting room 19:24 and 20:11): the view was compared by its edges with the first healthy minute after the start, so evening light and lamps looked like a turned camera. The zones stayed Can't see for hours, live too. Now each thumbnail cell is compared with its close surroundings, which takes the light out; the camera counts as moved when that has little in common with the reference, or fits it better after a shift. The reference follows healthy pictures over ten times `health.moved_seconds`; a picture that does not fit is never learned.
- Measured on recorder pictures of 24 and 25 December, all five cameras: from an afternoon picture straight to 28 evening and night pictures the old check said moved 12 times, the new one never. The same pictures shifted 3 % count as moved.
- `health.moved_level` is now how much the view differs (default 0.75, was a likeness of 0.5), so its help text, which said the opposite of what the code did, is right. No site had changed it.
- Limits: something covering part of the view, such as the glass door in front of Office floor on 24 December 17:04, was caught by the old check and mostly is not by the new one. A slow turn over many minutes is not seen. Not tried on a camera that really froze or was really turned, only on made-up pictures.

## D66. Nothing technical on a client's screen (2026-12-28)

- The list of API addresses (`/docs`, `/openapi.json`) is closed. `tools/export_openapi.py` still writes the file for us.
- No screen or API reply names a file, a folder, a setup line or a command. Where only we can help, it says "Contact Aivaura." `backend/tests/test_plain_words.py` checks every message in every language.

## D67. Camera status that holds still (2026-12-28)

- Why it jumped: this PC reaches the cameras over a USB Wi-Fi adapter, so all five dropped for 10 to 30 s again and again. The cure is a network cable.
- On the screens a drop reads "Reconnecting" for `camera.reconnect_grace_seconds` (60). `camera.weak_drops` (3) drops within `camera.weak_minutes` (30) read "Weak connection" until the camera has been steady that long. "Can't see" is for a drop that lasts or a wrong picture. When every camera drops, one notice says it is the network.
- Counts are not touched: a zone whose camera is not seen is Unknown at once, never Empty.

## D68. Aivaura's own login, and a signed list of features (2026-12-28)

- `/aivaura/` is in no menu of the client. Its API answers "Not found." to everybody else. Sign in takes a password and a 6 digit code from a phone app; one recovery code works once.
- The feature list is signed (Ed25519). The private key is made from the provider password (Argon2id) each time and never stored, so saving a change asks for the password. A list that was edited, copied from another site or replaced by an older one is not accepted. With no good list the site keeps the core only: cameras, zones, rules and alerts go on.
- The API checks every feature, not only the menu, and vision reads the same signed list for the safety kit and blocked cameras.
- Telegram, WhatsApp and Claude details can be entered on that page. They are stored encrypted and win over the lines in `local/dev.env`. Only the last 4 characters are ever shown.
- After the end date, reports and editing close. Alerts go on, because a safety product must not go quiet over a bill.
- A site without a provider login works as before, with everything on.
- Limit: this PC is in the client's hands. Somebody with full control of it and its database could put in a key of their own. Only running on our own hardware would stop that.

## D69. Access for each person (2026-12-28)

- The client's admin starts from a role and takes features and cameras away. Nobody can be given more than their role or the site has.
- Pictures, live video, reports, alerts and message links all follow the camera limit.
- Limit: a Telegram group or a WhatsApp number gets every alert. Messages cannot be limited per person.

## D70. Something in front of a camera, and the AI second look (2026-12-28)

- Runs on this PC, no charge. Each camera learns its normal view, day and night apart, in 60 s. The picture is compared in 16 by 9 tiles, and only solid patches of at least 3 by 3 tiles count, so people and light do not add up. Amounts: small 22 %, medium 35 %, large 50 %, for `health.blocked_seconds` (60).
- Zones behind the blocker are Unknown, never Empty. The other zones still count.
- "This is the new normal view" on Cameras teaches a camera again after things were moved on purpose. A smaller lasting change is taken over after 30 minutes.
- Measured on 341 saved alert pictures: ordinary change 0 % in the middle, 15 % or less in 95 of 100, 36 % at worst; a drawn 45 % blocker never read under 35 %. NOT tried: a real object in front of a camera.
- Limits: less than about a quarter of the view is not told apart from ordinary change. A blocker with only plain wall behind it is not seen. A view already blocked at the first start is learned as normal.
- **AI second look** (`backend/app/modules/ai_look/`, table `ai_looks`): the only outside AI in Sampati. It asks Claude (`claude-haiku-5-5`) what the thing is, and adds "It looks like: cloth." to the alert. It asks only when the PC already found a blocker, Aivaura gave the feature, a key was entered and `health.ai_look_per_day` (20) is not used up. One question per alert, one picture, heads already blurred.
- It never stops or closes an alert. No answer within `health.ai_look_timeout_seconds` (15) and the alert goes without the line. The answer must be one word from a fixed list, so writing in the picture cannot put words into an alert.
- About Rs 0.03 a question at December 2026 prices. The provider page shows the questions and cost of the last 30 days. Tests use a stand-in: NOT tried with a real key.
- New package `anthropic` 2.25.0 (Apache-2.0), the official one.

## D71. Alerts about people being there are quick, and the tracking settings work (2026-12-28)

- Found by playing public CCTV clips with hand-made labels (CAVIAR) through the real `CameraRunner`: with a "Nobody allowed" rule and no waiting time, somebody who stayed 3 to 5 seconds raised an alert in 1 of 17 cases, 5 to 10 seconds in 7 of 14, and the middle delay was 5.8 s.
- Why: the zone count was a middle value over 3 s and was then held for another 4 s (`count.state_hold_seconds`, meant only to stop the screens flickering); a new person had to score 0.7 although Settings says 0.40; and the tracker wanted two overlapping boxes in a row, which somebody running never gives at 2 checks a second. `track.start_confidence`, `track.match_overlap` and `zone.min_checks_per_second` were on Settings but nothing read them.
- Now: rules with "more than" or "at least" also look at the newest count, a middle value over 1.5 s without the hold (`ZoneCounter.fresh`). Rules about too few people, and the screens, still use the held count, so a short miss does not raise "nobody here". Unknown stays Unknown.
- Now: a person who scores `track.start_confidence` (default 0.6, was 0.7) counts from the first check. One wrong picture is still ignored, because the counts are middle values.
- 0.6 was picked over 0.5 and 0.7 on the same clips: people counted 79.7% (0.5: 81.6%, 0.7: 77.1%, before 67.3%), counts with nobody there 25 of 662 (0.5: 53 of 711, 0.7: 15 of 631, before 12 of 548). So a few more wrong counts than before are the price of the people found.
- Measured after: 15 of 18 and 10 of 12, middle delay about 1 s, 1 false alert in 97. Numbers and method: `docs/benchmarks/2026-12-28-proof-test.md`.
- The wait inside the rule comes on top. The "Nobody allowed" starting point now waits 1 s instead of 5 s (Akshat, 29 December 2026): on the same clips it caught 51 of 80 people who stayed 1 second or longer, with no false alert in 81; with 5 s it caught 14 of 86. Rules already saved keep their own time.
- 1.5 s is a constant (`FRESH_SECONDS`), not a setting: at 2 checks a second it is the shortest window that can still outvote one wrong picture.

## D73. Sampati is sold and switched by use case (2026-12-29, Akshat)
- A use case is a row in `use_cases` (migration 0028), not code: a check, a direction, a number, and words, time, priority, hours, permit, packs and price. 35 starters in seven packs come from `use_cases/starter.py` the first time the library is opened. Akshat adds more on `/aivaura/`.
- A pack is only a label that ticks several use cases at once.
- **What a use case watches for never changes after it is saved.** To watch for something else, copy it and retire the old one. Otherwise a sold name could quietly mean something new.
- The ticks, their camera numbers and the hidden pages are in the signed list (D68). Each tick is signed with its check, direction and number, so its id cannot be put on another rule. The API and vision both check this (`contracts/features.may_run`).
- A site whose list has no `use_cases` part is not limited: any rule can be made. That is every site from before, and a site set up with "keep all". A new site starts with an empty list. Once use cases are started on a site, there is no way back to "any rule" on the page; tick everything instead.
- A client's new rule must come from a use case they have. They choose the zone, time, hours, priority, and the number only where the use case allows it (never below 1, or "too many" would become "nobody"). Aivaura can still make any rule.
- Rules made before use cases go on. The client can change their time and zone but not what they watch for.
- Taking a use case away stops its rules on the screens at once and in vision at its next settings check, without a restart. The rules are kept and start again when it is given back. An end date never stops one.
- Cameras are counted from the switched-on rules, by the camera that counts for the zone. The API refuses a new camera above the number. Vision does not count cameras. A lowered number stops nothing that runs.
- A safety kit use case and the Safety kit switch go together: the page keeps them in step and the server refuses the mismatch.
- Pages that can be hidden: Live, Cameras, Zones, Rules, People, Change log, Settings. Today and Alerts always stay. Hidden Cameras, Zones and Rules can also not be changed through the API; People, Change log and Settings are refused there. Live is hidden as a page only: its pictures are also used elsewhere, so the API still gives them to a signed-in person.
- Prices are encrypted, only on provider routes, and never in the audit log. The library is one per PC; carrying it to other PCs is a later step of `PACKS_PLAN.md`.
