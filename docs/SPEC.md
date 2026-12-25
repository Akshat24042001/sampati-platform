# Sampati: Requirements (SPEC)

Version 0.1, written in Phase 0 on 18 December 2026. Source of truth for design is `docs/BLUEPRINT.md`; this file lists what must be testably true. "B" = blueprint section. "Task" = first task in `docs/TASKS.md` that proves it.

## 1. Requirements

### Safety rules (never break)
| ID | Requirement | B | Task |
|---|---|---|---|
| R1 | A zone whose cameras are all unhealthy is Unknown. No headcount measure returns a number for it and no headcount rule fires from it. | 1.2, 3.3 | P1-08, P2-07 |
| R2 | A camera becomes unhealthy when frames stop, freeze, go dark, blur or the view moves. Each cause is a named reason. | 3.2 | P1-08 |
| R3 | When a camera turns unhealthy, a camera alert is raised instead of a headcount alert. | 1.2 | P2-07 (event), P5 (sending) |
| R4 | Every incident stores: counts seen, times, rule version, model id, camera health, and who was told. | 1.2, 8 | P2-08 |
| R5 | A rule can be replayed on a saved clip before publish. Publish is blocked until a test ran, unless an Owner overrides with a logged reason. | 1.2, 4.4, 5.3 | P4 |
| R6 | Every user-made change writes an audit entry (who, what, old value, new value, from where, why) in the same transaction. | 1.2, 8 | P2-04 |
| R7 | The app's database user can insert into `audit_log` but cannot update or delete it. | 8 | P2-04 |
| R8 | No video or unblurred image leaves the box. Heads are blurred in snapshots, clips and alerts by default. | 1.2, 9 | P2-08 |

### Vision engine
| ID | Requirement | B | Task |
|---|---|---|---|
| R9 | One video source interface reads recorded files and RTSP the same way and samples at a set rate (default 2 per second; danger zones ask for 5, D23). | 2, 3.2 | P1-03 |
| R10 | Person detection runs RF-DETR Nano or Small through ONNX Runtime with no PyTorch in the running app. | 2 | P1-04, P1-05 |
| R11 | Detector, tracker, video source, measure and alert channel each sit behind one interface with a fake for tests. | 7.2 | P1-03 to P1-07 |
| R12 | Foot point is the bottom centre of the person box. A foot point exactly on a zone edge counts as inside. | 3.2 | P1-07 |
| R13 | Zone count is the median over a set window (default 3 s), so one missed frame changes nothing. | 3.2 | P1-07 |
| R14 | A zone seen by two cameras uses the higher healthy count, never the sum. | 3.3 | P1-07 |
| R15 | Areas to ignore and smallest person size remove detections before counting. | 4.2 | P1-05, P1-07 |
| R16 | Phase 1 accuracy: on 10 minutes of hand-counted office video, zone count is right in at least 90% of 10-second blocks (block rule in Assumption A3). | 11 | P1-10, P1-13 |
| R17 | Phase 1 speed: measured per-frame detection time is reported per model and per runtime, against the 15 ms target. If missed, a written hardware or model change is agreed. | 2.4, 11 | P1-11, P1-13 |
| R18 | All timers use an injected clock so hours of zone and rule logic test in milliseconds. | 11.1 | P1-07 |

### Customisation engine
| ID | Requirement | B | Task |
|---|---|---|---|
| R19 | Each setting is declared once with key, type, default, min, max, level, label, help, permission and risky flag. API and screen are generated from that list. | 4.1 | P2-03 |
| R20 | Effective value resolves rule > zone > camera > site > product default, and the API says where it came from. | 4.1 | P2-03 |
| R21 | Values outside min and max are rejected with a plain message. | 4.1 | P2-03 |
| R22 | Every row in section 3 of this file has a registry key. | 4.2 | P2-03 (core keys), later phases |
| R23 | Rules are stored as validated data (schema in B 4.3), never as code. | 4.3 | P2-07 |
| R24 | Measures are plugins with one interface. Version 1 has `people_in_zone`, `longest_stay_in_zone`, `seconds_since_last_person`, `line_crossings`, `camera_health`. | 4.3 | P2-07 (first), P4 (rest) |
| R25 | Zones, rules, shifts and detection settings are edited as drafts. Publish makes a new numbered version. Undo republishes an older one. | 4.4 | P2-06 (versions), P4 |
| R26 | `vision` picks up a published version without restart, confirms it, and keeps the old one if loading fails. | 4.4 | P2-08 (poll), P4 |
| R27 | Templates are data files that create zones and rules. | 4.5 | P6 |

### Incidents and alerts
| ID | Requirement | B | Task |
|---|---|---|---|
| R28 | A rule fires once when its limit is crossed for its time, then waits its cooldown. | 4.3 | P2-07 |
| R29 | Only one open incident per rule and zone, enforced by a database constraint. | 6.3 | P2-09 |
| R30 | Incident moves Open, Acknowledged, Resolved. It auto-resolves when the zone recovers, and the log says so. Real, False alert, Not sure is a separate mark. | 6.3 | P2-09 |
| R31 | Create-incident and send-alert calls accept an idempotency key. | 6.2 | P2-09 |
| R32 | The worker sends by Telegram, WhatsApp Cloud API and email from a jobs table, escalates if not acknowledged, and caps per-person alerts per hour. High severity is never grouped. | 3.1, 10, 5.4 | P5 |
| R33 | With internet down for 10 minutes, nothing is lost and nothing is sent twice. | 10, 11 | P5 |

### API, access, data
| ID | Requirement | B | Task |
|---|---|---|---|
| R34 | All endpoints under `/api/v1` reply `{"data","error"}` with the right status. Lists page and filter. | 6.2 | P2-02 |
| R35 | One live channel `/api/v1/live` pushes zone states, new incidents and health changes. | 6.2 | P2-10 |
| R36 | Frontend API types are generated from the OpenAPI file. | 6.2 | P2-11 |
| R37 | Passwords hashed with Argon2. Lockout after repeated failures. Access token in memory, refresh token in an httpOnly cookie. | 9 | P2-05 |
| R38 | Permissions are checked in the API for every endpoint. Roles at start: Owner, Admin, Supervisor, Viewer, Support (off by default). | 9.1 | P2-05 |
| R39 | Second login step for Owner and Admin. | 9 | P6 |
| R40 | Every non-global table has `site_id`. Times stored in UTC, shown in site time. A shift crossing midnight belongs to its start date. | 6.1 | P2-01, P3 |
| R41 | Camera passwords are encrypted with a key outside the database, never returned by the API, never logged inside an RTSP address. | 6.1 | P3 |
| R42 | System logs are JSON with one correlation id per request or incident. | 8 | P2-02 |
| R43 | CI fails if an AGPL or GPL package, Ultralytics, or `rfdetr[plus]` enters the shipped image without a written decision. | 2.2 | P1-01 |

### Interface
| ID | Requirement | B | Task |
|---|---|---|---|
| R44 | Colours and fonts come from the tokens in `docs/ui-reference.html`. No colour is hard-coded in a component. | 5.2 | P2-11 |
| R45 | All screen text is in language files. Every status shows a word with its colour. No em-dashes. | 5.1 | P2-11 |
| R46 | Every list has loading, empty (with next step) and error states. | 5.1 | P2-12 |
| R47 | Today shows open problems, the shift strip (Can't see as grey stripes) and "Can we trust today's numbers?". | 5.3 | P2-12 |
| R48 | Live view shows video with zone outlines only. Detection view shows the checked frames with boxes. H.265 sub streams get a plain message. | 3.4 | P3 |
| R49 | Unplug a camera: its zones show Can't see within 15 s and no Empty alert fires. | 11 | P3 gate |
| R50 | Camera wizard makes the installer confirm no toilets, changing or rest areas, and logs it. | 9 | P3 |
| R51 | The app shows the line "aid only, not a replacement for guards, light curtains, gas detectors or fire alarms". | 9 | P2-12 |

### Offline and power-cut recovery (B 3.5)
| ID | Requirement | B | Task |
|---|---|---|---|
| R52 | Every feature except outbound WhatsApp, Telegram and email works with the internet unplugged. The interface makes no request outside the box. | 3.5 | P2-11, P7-01 |
| R53 | Live video is read from cameras directly when reachable. A recorder channel is used only when configured. | 3.5 | P1-03, P3-01 |
| R54 | A local buffer process, separate from `vision`, keeps each sub stream on disk in one-minute files without re-encoding, for a set number of hours, and prunes before the disk fills. | 3.5 | P3-08 |
| R55 | `vision` saves a per-camera watermark at least every set number of seconds. | 3.5 | P2-08 |
| R56 | On start, each gap longer than a set limit becomes a catch-up job using local buffer, then recorder, then none. A gap with no source is stored Unknown with a reason (System was off, Power cut, Recorder had no video). | 3.5 | P5-06 |
| R57 | Catch-up uses the same engine as live and replay, never delays live work, and marks its incidents "found after restart" with their real time. | 3.5 | P5-06 |
| R58 | Catch-up findings reach each person as one summary. High severity items are named in it. None is sent as live. | 3.5 | P5-07 |
| R59 | A zone still Empty at the end of a gap keeps its real start time in the live timer. | 3.5 | P5-06 |
| R60 | Recorder and camera clock offsets are read without changing anything and used to correct catch-up times. | 3.5 | P1-14, P5-06 |
| R61 | After power returns, the box comes back with no visit: services start, database checks itself, cameras reconnect with growing waits, booting cameras are Unknown. | 3.5 | P5-08, P7-04 |
| R62 | Updates install from an offline bundle. | 3.5 | P7-03 |
| R64 | Before publishing camera, check rate or model changes, the screen compares the box's measured capacity with what the setup needs and blocks over-capacity publishing unless an Owner overrides with a reason. | 4.1, 2.4 | P4-07 |
| R65 | Any camera or zone setting can be applied to all or selected cameras in one step. | 4.1 | P6-03 |
| R63 | SMS (USB GSM modem) and phone call alert channels can be added behind the alert channel interface without changing the rule engine. | 3.5, 7.2 | P5-09 |

## 2. Assumptions (correct me if wrong)
- A1. Python 3.12 everywhere (see DECISIONS D3).
- A2. Phase 1 and 2 run natively on this Windows PC. Docker is needed from Phase 2 for PostgreSQL only.
- A3. A 10-second block is "right" when the smoothed count (median over `count.smoothing_seconds`) at the block's middle second equals the hand count for that block. Hand count = people whose feet are in the zone at the block's middle second. Both are taken at the same moment, so they compare like with like.
- A4. A zone is Unknown only when every camera covering it is unhealthy. If one is healthy, use it and mark the zone "partly seen".
- A5. Alert recipients are "alert groups" (people with phone numbers), separate from access roles. "Shift supervisor" and "plant manager" in B 4.3 are alert groups, not login roles.
- A6. Zone min and max people drive the zone state colour. A `people_in_zone` rule defaults to the zone's own limits.
- A7. Detection view frames are written by `vision` to disk as the latest annotated JPEG per camera and served by the API to Admins only.
- A8. `vision` learns about new published versions by polling `config_versions` (interval is a setting), not by database notifications.
- A9. Hand counts for Phase 1 are typed into a CSV template the tools generate.
- A10. Office test site (addresses taken from cam-era, nothing else): five Prama/Hikvision cameras at 192.168.1.201 to .205 (all answer on the video port from this PC), and a Hikvision-family recorder, very likely at 192.168.1.200 (the only other device with the video port open; login not tried).
- A11. Camera logins are imported once from cam-era's encrypted store by a tool that never prints them, then stored Sampati's own way (DECISIONS D14). The stored account is `admin`; a view-only user is safer (SPEC Q8).
- A12. Catch-up scouts key frames only, then checks the parts with people at the live rate. Checking key frames alone lost people who walk past (D53).

## 3. Settings registry coverage (B 4.2)
Full design with defaults, limits, levels and permissions: `docs/SETTINGS.md` (it wins over this table).

Entities (cameras, zones, rules, shifts, holidays, users, roles, contacts, templates) are edited on their own screens and versioned, not stored as registry keys. Scalar values go in the registry:

| B 4.2 area | Registry keys (level) | Phase |
|---|---|---|
| Cameras | `camera.checks_per_second` (site, camera), `camera.stream` sub/main (camera), `camera.paused` (camera) | 1, 3 |
| Detection | `detect.model` (site, camera), `detect.min_confidence` (site, camera, zone), `detect.min_person_px` (site, camera), `detect.ignore_areas` (camera), `count.smoothing_seconds` (site, zone) | 1, 2 |
| Health | `health.no_frame_seconds`, `health.frozen_seconds`, `health.dark_level`, `health.blur_level`, `health.moved_level` (site, camera) | 1, 3 |
| Zones | `zone.min_people`, `zone.max_people`, `zone.colour`, `zone.type`, `zone.working_hours` (zone) | 2, 3 |
| Rules | `rule.default_cooldown_seconds` (site, rule), `rule.publish_requires_test` (site, Owner only) | 2, 4 |
| Shifts | `site.timezone`, `site.week_off_days` (site) | 2, 6 |
| Alerts | `alert.quiet_hours`, `alert.max_per_person_hour`, `alert.offline_summary_after_minutes`, `alert.message_templates`, `alert.channels_enabled` (site) | 5 |
| Incidents | `incident.severity_names`, `incident.close_reasons`, `incident.note_required_for` (site) | 5 |
| Privacy | `privacy.head_blur` (site, camera; risky), `privacy.snapshot_keep_days`, `privacy.clip_keep_days`, `privacy.unblur_roles` (site) | 2, 6 |
| Access | `access.session_minutes`, `access.lockout_attempts`, `access.lockout_minutes` (site; floors fixed in code) | 2 |
| Look | `look.logo`, `look.accent_colour`, `look.language`, `look.date_format` (site) | 6 |
| Reports | `report.sections`, `report.schedule`, `report.recipients` (site) | 6 |
| System | `system.log_keep_days`, `vision.config_poll_seconds`, `vision.zone_sample_seconds` (site) | 2 |
| Recovery (B 3.5) | `recovery.enabled`, `recovery.min_gap_seconds`, `recovery.max_catchup_hours`, `recovery.load_percent`, `recovery.margin_seconds` (site); `buffer.keep_hours`, `buffer.min_free_disk_gb` (site); `camera.source` direct or recorder channel (camera); `clock.max_offset_seconds` (site) | 3, 5 |

Fixed in code, never in the registry: the five rules in B 1.2, the audit log, password rules, legal limits in B 9.

## 4. Questions and answers
Akshat answered on 18 December 2026 and left the rest to me ("you decide"). Decisions are in DECISIONS D17.

Answered or decided:
- Q2 Raw SQL: allowed inside Alembic migrations only (partitions, grants). Decided.
- Q3 HTTPS: Caddy internal CA, root installed once per device at setup (D16). Decided.
- Q5 Old high-severity alerts after an outage: sent on their own, marked "late", never folded into the summary. Others go in the summary. Decided.
- Q6 A4 and A5: confirmed as written. Decided.
- Q8 Recorder: Akshat confirmed 192.168.1.200 is the recorder.
- Q9 UPS: none today. A UPS becomes part of every install (D17).
- Q10 Offline alerts: screen plus sound now. SMS and phone call channels later, behind the alert channel interface (R63).

Still open:
1. Hand count of the 10-minute office clip I will record (needed at the Phase 1 gate).
2. A view-only login for the recorder in this repo's `.env`, never in chat. Until then the recorder part of P1-14 waits. Cameras use the imported `admin` login.
3. Pilot box: borrow one Intel mini PC before buying, if possible.
4. From B 13: first market, WhatsApp business number.
