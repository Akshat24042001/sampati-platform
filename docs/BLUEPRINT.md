# Sampati: Build Blueprint

Version 1.0, 18 December 2026. This is the source of truth for the build. Section numbers are stable, so tasks can point to them (for example "see 6.3").

## 1. What we are building

Sampati is a local application that reads a factory's existing CCTV, watches marked zones, and tells the right person when something is wrong. An admin sets up and changes everything from the screen. No code change, no config file, no restart.

### 1.1 The three jobs in version 1

1. **Zone headcount and cover:** is the right number of people in each zone, right now and across the shift?
2. **Danger zone entry:** someone entered a place where nobody, or only a few people, should be.
3. **Unattended post:** a boiler, reactor or control room has had nobody for too long.

All three use one engine: detect a person, check which zone their feet are in, run a timer.

### 1.2 Five rules the product never breaks

1. **"Can't see" is never "empty".** If a camera is offline, frozen, dark or blocked, its zones become Unknown and no headcount rule may fire from them. A camera alert goes out instead.
2. **Every alert can explain itself.** The app stores what was seen, which rule version ran, which model ran, and who was told.
3. **Nothing goes live untested.** Every rule can be replayed on recorded video before it is published.
4. **Everything is logged.** Who changed what, from which value to which value, and when.
5. **Video stays on site.** Only alerts leave the building, and heads are blurred by default.

### 1.3 Not in version 1

Face recognition, attendance, individual efficiency scores, mood detection, sleep detection, cloud hosting, a mobile app, billing, and many clients on one server. Do not build them, stub them, or leave half-built menu items for them.

**Changed 22 December 2026 (Akshat, for the Panila Chemicals demo):** two zone-level measures are allowed. (1) **No movement in zone**: how many people in a zone have barely moved for a set time. It never names, scores or stores a person; only the zone count is kept. (2) **Safety kit check (Preview)**: an admin types items such as helmet or vest, and the zone counts people missing them. It is marked Preview until tested on the client's cameras. Per-worker working or idle time, and anything that identifies a person, stay out.

## 2. Tech stack

The base follows Akshat's standard stack from earlier projects: FastAPI, PostgreSQL, Next.js. The vision parts are new.

| Layer | Choice | Why this one |
|---|---|---|
| Person detection | RF-DETR Nano or Small | Apache 2.0 licence for Nano to Large, so closed commercial use is free |
| Tracking | ByteTrack from the `trackers` package | Apache 2.0, light, and swappable in one line |
| Model runtime | ONNX Runtime | One code path for Intel, NVIDIA and plain CPU |
| Video decode | PyAV (FFmpeg) | Handles RTSP and recorded files the same way |
| Live video in browser | go2rtc | MIT licence, turns RTSP into browser video, and opens one connection per camera |
| API | Python, FastAPI, Pydantic v2 | House standard |
| Database | PostgreSQL, SQLAlchemy 2 async, Alembic | House standard |
| Background jobs | A worker process with a jobs table in PostgreSQL | No Redis or Celery to run on a small factory box |
| Admin interface | Next.js App Router (static export), TypeScript, Tailwind, shadcn/ui | House standard, and a static build needs no Node server on site |
| Data fetching and state | TanStack Query, Zustand for login state only | House standard |
| Zone drawing | Konva (react-konva) | Good polygon editing over an image |
| Charts | Recharts for simple charts, plain SVG for the shift strip | Small and enough |
| Web server | Caddy | Serves the interface and proxies the API with HTTPS on the local network |
| Packaging | Docker Compose on Ubuntu LTS | One command to install, update or roll back |
| Alerts | WhatsApp Cloud API, Telegram for testing, email; later SMS through a USB GSM modem and phone calls | Official WhatsApp only, never unofficial libraries. SMS works with no internet |
| Quality | ruff, mypy, pytest, import-linter, ESLint, Vitest, Playwright | Catches mistakes without spending tokens |

### 2.1 Version rule

Versions seen during research: go2rtc 1.10.0, `trackers` 2.7.0. For everything else, check the current stable version in the first phase, pin it in the lock files, and list it in `docs/DECISIONS.md`. Never write a version from memory.

### 2.2 Licence traps

- **Ultralytics YOLO is banned in this repo.** It is AGPL-3.0, so a closed product needs their paid licence. The December office test script used it. That was fine for learning, but not for a product.
- **RF-DETR Atto, Femto, Pico, XL and 2XL** use a different licence. Only Nano, Small, Medium and Large are allowed.
- If RF-DETR is too slow on the target box, test YOLOX, which is also Apache 2.0.
- **FFmpeg builds differ.** PyAV's own code is permissive, but ready-made packages bundle FFmpeg, and some FFmpeg builds include GPL parts. Before shipping to a client, confirm which build is inside and use an LGPL one. Not verified yet, so it is a Phase 0 check.
- CI must fail if a package with an AGPL or GPL licence enters the shipped image without a written decision.

### 2.3 Why not just sell Frigate

Frigate is a strong open source NVR with MIT code, zones and loitering time. Its name and logo are trademarks and can't be used. Its setup is also built around cameras and clips, not shifts, required headcount, escalation and rule approval, and that second part is what a factory pays for. Use Frigate for one thing: a quick sanity check on a new site's cameras if our own reader struggles.

### 2.4 Hardware

Measure, don't guess. The sum is simple:

**cameras × checks per second = detections per second needed.** 8 cameras × 5 checks = 40 per second, so each detection must finish in under 25 ms. Keep 40% spare, which means a target of 15 ms.

| Situation | Box |
|---|---|
| Building and testing | Akshat's Windows PC. Check for an NVIDIA GPU first |
| Every deployment (D23) | PC with an NVIDIA GPU, RTX 3050 class or better, 16 GB RAM, 512 GB SSD. About 7 cameras at 2 checks a second today; more after P3-09 |
| 1 to 3 cameras, no NVIDIA | Allowed only after the box's own install benchmark passes the capacity check. Intel mini PC on OpenVINO not yet measured on its built-in graphics |
| More cameras than one box fits | A bigger NVIDIA GPU, or a Jetson after benchmarking |

Published Intel timings are for other models. No trustworthy RF-DETR timing on Intel graphics was found, so Phase 1 measures it **before** any hardware is bought. Phase 1 results are in D23. The box stays in the control room or office, never in an area with flammable vapour.

## 3. Architecture

### 3.1 Four running parts

| Part | Job | If it dies |
|---|---|---|
| `vision` | Reads cameras, detects people, works out zone state, runs rules, writes events | Restarts itself. Zones show Unknown meanwhile |
| `api` | Login, settings, rules, incidents, reports, live updates | Vision and alerts keep working |
| `worker` | Sends alerts, escalates, makes reports, cleans old data, backs up | Jobs wait in the table and resume |
| `go2rtc` | Live video for the browser | Only live view is lost |

PostgreSQL holds all state. Snapshots and clips sit on disk, with only their paths in the database.

### 3.2 Flow of one alert

1. `vision` reads the camera's sub stream at 5 frames a second.
2. It checks picture health: arriving, not frozen, not dark, not blurred or moved.
3. It detects and tracks people. Foot point = bottom centre of the box.
4. It decides which zone polygon holds each foot point.
5. It smooths the count, using the median over the last few seconds, so one missed frame changes nothing.
6. It updates the zone state and checks the published rules.
7. When a rule's time limit is crossed, it saves one incident, a snapshot, a short clip and the full reason.
8. `worker` sends the alert, tracks delivery and escalates if nobody acknowledges.

### 3.3 Zone states

| State | Meaning | Shown as |
|---|---|---|
| Covered | Count is within the limits | Green, "Covered" |
| Short | Some people, but fewer than needed | Ochre, "Short" |
| Empty | Needed at least one, has none | Clay red, "Empty" |
| Over limit | More people than allowed, including a danger zone entry | Clay red, "Too many" or "Entry" |
| Unknown | Camera can't be trusted now | Grey stripes, "Can't see" |
| Off | Outside the zone's working hours | Blank |

A zone may be covered by two cameras. In version 1, take the higher count of the two and never add them, because the same person can be in both.

### 3.4 Live view, honestly

Live video and detection run on different paths, so boxes drawn over live video will lag and look wrong. Live view therefore shows video with zone outlines and state only. A separate **Detection view**, for admins, shows the exact frames the model checked with boxes burnt in.

Browsers often can't play H.265. If a sub stream is H.265, show a clear message asking for H.264 on the sub stream. Never change a client's recorder settings from our app.

### 3.5 Offline, power cuts and catching up (added in Phase 0)

The product must keep working with no internet, and after a power cut it must recover by itself and find what happened while it was off.

**What can fail, and what we do**

| What is down | What still exists | What Sampati does |
|---|---|---|
| Internet only | Everything on site | Works fully. Screen alerts and sound still fire. WhatsApp, Telegram and email wait in the queue (B 10) |
| Sampati box (crash or power), cameras and recorder still on | Recorder has the video | On restart, catch up from the local buffer or the recorder, then report "found after restart" |
| Sampati's reader process only | Local buffer keeps recording (separate process) | Catch up from the local buffer |
| One camera | Nothing for that camera | Its zones are Unknown, "Can't see". Never Empty |
| Recorder only | Cameras, read directly | Normal work. Catch-up from the recorder is not possible until it is back |
| Whole site power | Nothing was recorded | The gap is Unknown with the reason "Power cut". Never Empty, never alerts |

**Rules**
1. Read live video **directly from each camera** when it is reachable. Use the recorder for catch-up only. Use a recorder channel for live only when cameras sit behind the recorder's own PoE ports.
2. A small **local buffer** process copies each sub stream to disk in one-minute files, without re-encoding, and keeps them for a set number of hours. It is separate from `vision`, so a `vision` crash loses nothing. It also supplies incident clips.
3. `vision` saves a **watermark** per camera: the time of the last frame it fully processed. It saves this to the database every few seconds.
4. On start, any gap between the watermark and now that is longer than a set limit becomes a **catch-up job**. Sources are tried in order: local buffer, recorder playback, then none. With no source, the gap is stored as Unknown with its reason.
5. Catch-up runs **the same engine** as live and as rule replay (4.4), in two passes (D53): key frames only to find where anyone is seen or the picture looks frozen (D65), then those parts at the live check rate. It works on one camera at a time at a limited load, so it does not slow live work. Its incidents carry the real time they happened and a "found after restart" mark.
6. Findings from catch-up go out as **one summary per person**: "While Sampati was off, 10:02 to 11:40, 3 things happened". High severity items come first in it and are also sent one by one, marked as found later (D17). They are never sent as if they were live.
7. If a zone was still Empty at the end of the gap, the live timer continues from when it really started. It does not start again from zero.
8. Recorder and camera clocks are read without changing them, and their offset from the box is used to correct catch-up times. A large offset is shown in System health.
9. The box restarts by itself after power returns: BIOS set to power on, services start on boot, database checks itself, cameras reconnect with growing waits. A camera that is still booting is Unknown, not Empty.
10. Nothing in the interface loads from the internet. Fonts, scripts and models ship inside the install. Updates come as an offline bundle (USB) as well as online.
11. A small UPS for the box, the recorder, the PoE switch and the router is part of the install, not an extra. With it, a short power cut leaves no gap at all.

**Limits we tell the client plainly:** the office recorder gives back its video at up to 16 times real time, one camera at a time, so a 15 hour night of five cameras takes about 7.5 hours or more (measured 10 times real time on empty hours, D53). Other recorders must be measured (`python -m tools.recorder_speed`). Catch-up covers a set number of hours. When everything lost power, nothing was recorded, so nothing can be checked.

## 4. The customisation engine

This is the heart of the product. Build it early and build everything on top of it.

### 4.1 Settings registry

Every setting is declared once in code with: key, type, default, minimum and maximum, level it applies to, plain label, help text, who may change it, and whether it is risky. The API and the settings screen are both **generated from that list**. Adding a setting means adding one entry, with no new screen.

Levels, from weakest to strongest: product default, site, camera, zone, rule. The screen always shows where a value comes from, for example "5 seconds, from Site", with a "Reset to site value" action.

### 4.2 What an admin can change from the screen

| Area | Examples |
|---|---|
| Cameras | Add, rename, pause, replace, checks per second, sub or main stream |
| Detection | Model, confidence, smallest person size, areas to ignore |
| Zones | Shape, name, colour, type, minimum and maximum people, working hours |
| Rules | Everything in 4.3 |
| Shifts | Names, timings, breaks, weekly off, holidays, shifts crossing midnight |
| Alerts | Channel, people, quiet hours, escalation steps, hourly limit, message text |
| Incidents | Types, severity names, closing reasons, required notes |
| Privacy | Head blur, how long to keep snapshots and clips, who can unblur |
| Access | Roles, and what each role can see and do |
| Look | Client logo, accent colour, language, date format |
| Reports | Sections, schedule, who receives them |

What stays in code: the five rules in 1.2, the audit log, password rules, and the list of legal limits in section 9. An admin must not be able to switch these off.

### 4.3 Rule builder

A rule reads as one sentence, and every bold part is a dropdown:

> When **people in zone** in **Boiler room** is **fewer than 1** for **3 minutes** during **every shift**, tell **shift supervisor** by **WhatsApp and screen**. If nobody acknowledges in **5 minutes**, tell **plant manager**.

It is saved as checked data, never as code:

```json
{
  "name": "Boiler room must never be empty",
  "measure": "people_in_zone",
  "zone_ids": ["z_boiler"],
  "compare": "lt",
  "value": 1,
  "for_seconds": 180,
  "schedule": "every_shift",
  "severity": "high",
  "cooldown_seconds": 600,
  "actions": [
    {"after_seconds": 0, "to": "role:shift_supervisor", "by": ["whatsapp", "screen"]},
    {"after_seconds": 300, "to": "role:plant_manager", "by": ["whatsapp"],
     "if": "not_acknowledged"}
  ]
}
```

Measures in version 1: `people_in_zone`, `longest_stay_in_zone`, `seconds_since_last_person`, `line_crossings`, `camera_health`. Each measure is a small plugin with one interface, so a later one such as "helmet missing" drops in without touching the rule engine.

### 4.4 Draft, test, publish, undo

- Zones, rules, shifts and detection settings are edited as a **draft**. The live system does not change.
- **Test** replays the draft on a saved clip, or on the last 24 hours of stored zone counts, and shows each moment it would have fired, next to what the live rule did.
- **Publish** makes a new numbered version. `vision` loads it without a restart and confirms it. If loading fails, the old version keeps running and the admin is told.
- **Undo** republishes any older version in one click. **See changes** shows old and new values side by side.
- A new zone shape can only be tested on clips, because old counts belong to the old shape. The screen must say so.

### 4.5 Templates

Ready-made sets of zones and rules an admin can apply and then edit: chemical plant, ship recycling yard, plastic moulding, godown. They are data files, so adding an industry needs no code.

## 5. Interface

Reference: `docs/ui-reference.html` shows three finished screens with the colour and type tokens. Match it.

### 5.1 Principles

1. The first screen answers "what needs me now?", not "how many charts do we have?"
2. Plain words. "Can't see", not "stream degraded". Never show "inference", "RTSP", "threshold" or "webhook" outside Detection and System health.
3. Buttons say what happens: "Publish rule", "Acknowledge". The message after it uses the same word.
4. Colour always comes with a word, because some users are colour blind and some monitors are poor.
5. Every list has an empty state that tells the user the next step, plus loading and error states.
6. All text lives in language files from day one. Start with English, then add Gujarati and Hindi checked by a native reader.

### 5.2 Look

Sampati's own brand: paper background, forest green, ochre, clay. Instrument Sans for text, JetBrains Mono for times and counts. No purple, no gradients, no glass effects. A dark version for control rooms uses the same tokens. If the Sampati website's CSS is available, its exact colour values win.

### 5.3 Screens

| Screen | What it does | Detail that matters |
|---|---|---|
| **Today** | Open problems, then the shift strip, then "Can we trust today's numbers?" | The shift strip is the signature view: one row per zone, coloured by state, with grey stripes for Can't see |
| **Live view** | Grid of cameras with zone outlines | Saved layouts, full screen for a TV, pause feeds that are off screen |
| **Incidents** | List, snapshot or clip, why it fired, what happened next | Real, False alert, Not sure. Keyboard keys for fast review |
| **Reports** | Cover per zone and shift, response time, false alert rate | Print view, Excel and PDF, scheduled sending |
| **Cameras** | Add in four steps: address, test picture, name, zones | Plain reasons for failure: wrong password, port closed, H.265 |
| **Zones and posts** | Draw on a frozen picture from the camera | Shows sample people from the last hour so the shape can be checked against real feet |
| **Rules** | Sentence builder with the test result beside it | Publish stays disabled until a test has run, unless an Owner overrides with a reason |
| **People and shifts** | Users, roles, phone numbers, shifts, holidays | A grid of roles against permissions |
| **Settings** | Generated from the registry, with search | Shows where each value comes from and when it last changed |
| **Logs** | Four tabs, see section 8 | Filter by person, item and date. Export |
| **System health** | Load, disk, queue, model speed, backup age, version | Each problem has one clear fix |

### 5.4 Small things that make it feel smart

- Ctrl K opens search across cameras, zones, rules, settings and incidents.
- A setup checklist shows on first run and disappears when complete.
- If a rule gets many False alert marks, the app suggests one specific change, for example "Most false alerts last under 40 seconds. Try 60 seconds instead of 30." It never changes anything by itself.
- If one supervisor gets too many alerts in an hour, the rest are grouped into one message. High severity alerts are never grouped or held back.
- Works on a phone for Today and Incidents. Drawing zones is for desktop only.

## 6. Data and API

### 6.1 Main tables

| Group | Tables |
|---|---|
| Place | `sites`, `cameras`, `zones`, `zone_cameras` |
| Setup | `config_versions`, `rules`, `templates`, `setting_values` |
| Time | `shifts`, `shift_breaks`, `holidays` |
| What happened | `zone_samples`, `zone_state_periods`, `camera_health_periods`, `incidents`, `incident_media`, `incident_notes` |
| Alerts | `contacts`, `notifications`, `jobs` |
| Access | `users`, `roles`, `role_permissions`, `sessions` |
| Logs | `audit_log`, `system_log` |
| Models | `detection_models`, `benchmarks`, `test_clips`, `replay_runs` |

Rules for tables:

- Every table except the global ones has `site_id` from day one, even with one site per box.
- Store time in UTC and show it in the site's time zone. A shift crossing midnight belongs to the date it started.
- `zone_samples` keeps one row per zone every 10 seconds, split by month. `zone_state_periods` stores start and end of each state, and reports read from that.
- Published versions and the audit log are never edited or deleted by the app.
- Camera passwords are encrypted with a key kept outside the database. The API never returns them, and no log may contain an RTSP address with a password.

### 6.2 API

- All under `/api/v1`. Replies use the house format: `{"data": ..., "error": null}`, or `{"data": null, "error": "plain message"}` with a correct HTTP status code.
- Lists have paging and filters. Anything that creates an incident or sends an alert accepts an idempotency key.
- One live channel, `/api/v1/live`, sends zone states, new incidents and health changes.
- TypeScript types are generated from the API's own OpenAPI file. Nobody writes them by hand.

### 6.3 Incident life

Open, then Acknowledged, then Resolved. An incident also resolves by itself when the zone recovers, and the log says it did. The mark of Real, False alert or Not sure is separate and can be added at any time. A rule can have only one open incident per zone, enforced by a database constraint and not just by code.

## 7. Code structure and house rules

### 7.1 Folders

```
sampati/
  CLAUDE.md            short rules, loaded in every session
  docs/                BLUEPRINT, SPEC, TASKS, DECISIONS, PROGRESS, ui-reference
  .claude/agents/      architect, builder, reviewer, runner, scribe, Explore
  backend/
    app/
      core/            config, database, security, settings registry, errors
      modules/         one folder per feature
        cameras/       router, schemas, service, repository, models, tests
        zones/  rules/  incidents/  alerts/  shifts/  reports/
        access/  settings/  logs/  health/
      worker/          job runner
    alembic/
  vision/
    sources/  health/  detect/  track/  zones/  measures/  rules/  replay/
  contracts/           shared Pydantic models used by backend and vision
  frontend/src/
    app/               routes only, kept thin
    features/          same names as backend modules
    components/ui/     shadcn components
    lib/               api.ts, live.ts, i18n
  tools/               check, benchmark, replay, licence check
  infra/               compose, Caddy, install, backup, restore
  tests/clips/         small test videos, kept out of git
```

### 7.2 Module rules

1. `router` handles HTTP only. `service` holds the logic. `repository` is the only place that touches the database. `models` are tables. `schemas` are inputs and outputs.
2. A module may call another module's `service`, never its repository or models. `import-linter` enforces this.
3. `vision` never imports from `backend`. They share only `contracts` and the database.
4. Detector, tracker, video source, measure and alert channel each sit behind one small interface, with a fake version for tests.
5. Keep files under about 300 lines and functions under about 50. Split by meaning, not just to meet the number.

### 7.3 House rules carried over

From the Context Store rule file: no secrets in code; no raw SQL, use the ORM; login tokens in memory with the refresh token in an httpOnly cookie; type hints everywhere; no `any`; ruff; Alembic for every schema change; async database sessions; logging and never `print`; shadcn/ui and Tailwind only; all calls through `src/lib/api.ts`; status as plain word plus colour; PascalCase components, camelCase utilities, kebab-case routes, snake_case Python; no over-engineering.

### 7.4 House rules changed for this project, with reasons

| House rule | Here | Why |
|---|---|---|
| Celery for all background work | Jobs table and one worker | A small factory box should not run and monitor Redis too |
| Next.js as a server | Next.js static export | Nothing extra to run or patch on site |
| Python 3.11 exactly | 3.11 unless a needed package has dropped it, then the lowest version they all support | Vision packages move fast. Record the choice |
| Custom CSS files not allowed | One file for colour and type tokens | Needed for client accent colour and dark mode |

### 7.5 If Akshat adds more rules

Put them in `docs/HOUSE_RULES.md`. They win over 7.3 and 7.4. If one clashes with section 1.2, 2.2 or 9, stop and ask.

## 8. Logging

| Log | Answers | Kept |
|---|---|---|
| **Changes** (audit) | Who changed what, old value, new value, from where, why | At least 1 year |
| **Alerts** | Who was told, how, when it was delivered, read or failed | At least 1 year |
| **Decisions** | Why a rule fired, with counts, times, versions and camera health | Same as the incident |
| **System** | Errors, restarts, camera drops, slow detection | 90 days, adjustable |

- Viewing an unblurred image, exporting data, failed logins and support access are all logged as changes.
- The app's database user can add to the audit log but cannot update or delete from it.
- System logs are JSON with one shared ID per request or incident, so a single incident can be followed from frame to WhatsApp message.

## 9. Security, privacy and law

- India's DPDP Rules 2025 ask for encryption, access control, logs, backups and one year of log retention, with breach notice details due within 72 hours. These duties start on 13 May 2027. Build for them now.
- Ask a lawyer two things before the first paid site: how long snapshots should be kept, and what written notice workers need. This document is not legal advice.
- No cameras or zones in toilets, changing rooms or rest areas. The camera wizard makes the installer confirm this, and the confirmation is logged.
- Heads blurred in snapshots, clips and alerts by default. Blur uses the top part of the person box, so test it at each camera angle.
- Passwords hashed with Argon2, a second login step for Owner and Admin, lockout after repeated failures, short sessions.
- No open ports to the internet and no port forwarding. Remote support goes through a private VPN that the client switches on, and every use is logged.
- This app is an aid. It must never be wired or sold as a replacement for a machine guard, light curtain, gas detector or fire alarm. Put this line in the app and in the contract.

### 9.1 Roles at the start

| Role | Can do |
|---|---|
| Owner | Everything, including roles and overrides |
| Admin | Cameras, zones, rules, shifts, settings |
| Supervisor | Today, Live, acknowledge and mark incidents for their zones |
| Viewer | Today and Reports, read only |
| Support | Sampati staff, off by default, time limited, fully logged |

Permissions are checked in the API. Hiding a button is not security.

## 10. Alerts

- Meta's listed price for a WhatsApp utility message to an Indian number is ₹0.115, plus 18% GST. Twenty alerts a day to three people is 1,800 messages a month, or about ₹245.
- It needs a verified Meta business account, a dedicated number, an approved message template and each person's opt-in. **Start this now**, because approval time isn't in our control.
- Until it is approved, use Telegram for testing and on-screen alerts with sound.
- If the internet is down, the screen alert still works and messages wait in the queue. Anything older than 30 minutes is sent as one summary, not as a flood.

## 11. Build order

Each phase ends at a gate. If the gate fails, fix it or change the plan. Do not start the next phase.

| Phase | Build | Gate to pass |
|---|---|---|
| **0. Notes** | SPEC, TASKS, DECISIONS, PROGRESS. No app code | Akshat replies APPROVED |
| **1. Proof** | Read a recorded clip, detect, track, zone count, benchmark. No interface | 10 minutes of hand-counted office video: zone count right in at least 90% of 10-second blocks. Speed target in 2.4 met or hardware plan changed |
| **2. Thin slice** | Database, login, audit log, settings registry, one zone, one rule, one incident on the Today screen | A person leaves a zone in a clip and an explained incident appears, end to end |
| **3. Cameras and zones** | Camera wizard, health checks, live view, zone drawing | Unplug a camera: zones show Can't see within 15 seconds, and no false Empty alert |
| **4. Rules** | Sentence builder, schedules, test on clips, publish, undo | Publish and undo without a restart. 50 staged events: at least 95% caught |
| **5. Alerts and incidents** | Worker, Telegram, WhatsApp, escalation, review, clips | Internet off for 10 minutes: nothing lost, nothing sent twice |
| **Pilot line** | Enough for a paid pilot | Under 3 false alerts per camera per day over 5 office days |
| **6. Full admin** | Reports, roles grid, all settings, four logs, system health, templates, Gujarati and Hindi | Akshat sets up a new camera and rule in 10 minutes with no help |
| **7. Hardening** | Installer, backup and tested restore, update and roll back, security check | 72 hours non-stop with no growing memory use. Power cut recovery without a visit |

The accuracy and speed figures are our own targets, not published benchmarks.

**Straight talk on time:** phases 0 to 5 are the pilot. Phase 6 is what makes it look like a product. Do not delay the first pilot for phase 6.

### 11.1 Tests that must exist

- Zone and rule logic with fake detections and a fake clock, so hours are tested in milliseconds.
- Edge cases: person on the zone line, two people overlapping, feet hidden behind a machine, shift change at midnight, camera freeze, clock change, rule published during an open incident.
- A fixed set of labelled clips. Any change to the model or settings must not lower the score.
- One full browser test: log in, draw a zone, test a rule, publish it, see an incident, mark it.

## 12. Working with Claude Code without burning credits

### 12.1 Who does what

| Work | Model | Why |
|---|---|---|
| Plans, architecture, hard bugs, gate reviews, security | Opus | A wrong decision here costs the most |
| Writing code, tests and screens from a clear task | Sonnet | Half of Opus's list price per token |
| Finding files, running checks, small edits, updating notes | Haiku | One fortieth of Opus's list price on prompts up to 100,000 tokens |

List prices per million tokens, input and output: Opus 5.5 $4 and $20, Sonnet 5.5 $2 and $10, Haiku 5.5 $0.10 and $0.50. On a Claude plan you use limits, not dollars, but the proportion is a useful guide.

### 12.2 What really saves credits

1. **Short sessions.** Every message resends the conversation. Run `/clear` after each task. The notes in `docs/` carry the memory.
2. **Noisy work in Haiku.** Test output and file searches stay in the helper, and only a short summary returns.
3. **Small, exact tasks.** Each task names its files, its blueprint section and its pass check.
4. **Don't over-delegate.** Every helper starts from zero and reads files again. For a change in one or two known files, the main session should just do it.
5. **Tools before tokens.** Linters, type checks and import rules catch mistakes for free.
6. **Two-strike rule.** If Sonnet fails the same check twice, stop and give Opus the exact error. Don't let it loop.
7. **Check `/usage`** at each gate. It shows tokens by model. If Haiku shows almost nothing, the routing isn't working.

### 12.3 How it is wired

`.claude/settings.json` sets the main model to `opusplan`, which uses Opus in plan mode and Sonnet for the work. The files in `.claude/agents/` fix the model for each helper. `Explore` is redefined to run on Haiku, because the built-in one otherwise follows the main model. Helpers can't start more helpers.

## 13. Open points for Akshat

1. Which clip can be used for Phase 1? Best: 10 minutes from the office camera with people walking in and out.
2. Does the office PC have an NVIDIA GPU?
3. The office recorder's address and a view-only login. Never paste the password in chat. Put it in `.env`.
4. Is the first market Panila Chem or an Alang yard? The engine is the same. Only the template and first rules change.
5. Which number and business account will Sampati use for WhatsApp?

## 14. Sources checked, 18 December 2026

- Ultralytics licensing: https://www.ultralytics.com/licensing
- RF-DETR licences: https://roboflow.com/model-licenses/rf-detr
- Trackers: https://trackers.roboflow.com/develop
- go2rtc: https://pkg.go.dev/github.com/AlexxIT/go2rtc@v1.10.0
- Frigate licence and trademark: https://github.com/blakeblackshear/frigate
- WhatsApp India rates: https://www.messagify.in/blog/whatsapp-api-pricing-india
- DPDP Rule 6: https://www.dpdpa.com/dpdparules/rule6.html
- DPDP dates and breach notice: https://www.dsci.in/files/content/knowledge-centre/2025/Insight-Brief-on-DPDP-Rules.pdf
- Claude Code models: https://code.claude.com/docs/en/model-config
- Claude Code helpers: https://code.claude.com/docs/en/sub-agents
- Claude Code costs: https://code.claude.com/docs/en/costs
- Claude model prices: https://www.morphllm.com/anthropic-claude-api-pricing
