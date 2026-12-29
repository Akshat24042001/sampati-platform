# Sampati

## Start without commands

Double-click `Start Sampati.bat` and choose 1. It starts Docker Desktop if needed, picks a free port from
8000, starts everything without the demo data and opens the browser. The same menu makes a new Owner login
and stops the database. Every step in plain words: `docs/START_HERE.md`.

## Start everything (one command)

Needs Windows, Python 3.12, Docker Desktop (running), Node 24 and pnpm 9. Once:

```
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev,backend,vision]"
```

Then, every time:

```
.venv/Scripts/python tools/start.py
```

It makes `local/dev.env` with random passwords if missing, starts the database, updates the tables,
adds the demo camera, zone and rule, builds the screens if needed, and runs the API and the vision
service together. The first time it asks for your Owner username and password in the same window.
Open http://127.0.0.1:8000. Ctrl+C stops it. A part that stops is started again by itself (D62). For a new place with other cameras see `docs/NEW_SITE.md`.

Languages: buttons on the first tab of Settings change every screen, the name Sampati and the alert messages for everyone (D61, D64). Screen text is in `frontend/src/lang/`, alert and settings text in `backend/app/modules/*/lang/`.

Local buffer: `python -m buffer.service` (also started by `tools/start.py`) copies each enabled camera from go2rtc into one-minute `.mkv` files in `local/buffer/<camera id>/`, keeps `buffer.keep_hours` and frees the oldest when disk is under `buffer.min_free_disk_gb`. Runs apart from vision.

Options: `--port N`, `--build` (rebuild the screens even if nothing changed; changed screens are rebuilt by themselves), `--no-demo` (an empty site instead of the demo), `--no-vision`. Only one copy runs per folder.
Start with Windows: option 5 of `Start Sampati.bat` (`tools/autostart.py`, `tools/windows_tasks.py`), see `docs/START_HERE.md` 2b. `--unattended` is for that use.
`--lan` lets phones and PCs on the same office network open Sampati (prints the address). Never forward the port on the router. Over plain http a page reload asks for login again, because the login cookie needs HTTPS (P7-01 adds it). From outside the office: see `docs/REMOTE_ACCESS.md` (Tailscale VPN, HTTPS, nothing opened to the internet). Demo script and morning checklist: `docs/DEMO.md`.
The detection model `models/rfdetr-nano.onnx` must be present (see "Re-exporting the detection model").

## Setup (Windows, Python 3.12 required)

```
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev,backend,vision]"
cp .env.example .env
```

## Frontend dev start

```
pnpm -C frontend install
.venv/Scripts/python tools/export_openapi.py   # writes frontend/openapi.json (no server needed)
pnpm -C frontend gen:api                       # writes src/lib/api-types.ts, commit both
pnpm -C frontend dev                           # http://localhost:3000, /api goes to 127.0.0.1:8000
pnpm -C frontend lint && pnpm -C frontend typecheck && pnpm -C frontend test
pnpm -C frontend build                         # static export to frontend/out
```

Needs Node 24 and pnpm 9. Screen text lives in `frontend/src/lang/en.json`. Colours come from
theme tokens in `src/app/globals.css`; a hex colour in code fails lint. Run the backend first
(next section) to sign in.

## Backend dev start

```
.venv/Scripts/python -m pip install -e ".[dev,backend,vision]"
.venv/Scripts/python tools/dev_env.py        # makes local/dev.env with random passwords, once
docker compose -f infra/compose.dev.yml --env-file local/dev.env up -d
.venv/Scripts/python -m alembic -c backend/alembic.ini upgrade head
.venv/Scripts/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The database listens on 127.0.0.1:5433 only. Migrations run as `sampati_owner`; the app uses
`sampati_app` (data rights only). Database tests make a throwaway database on this server and
fail, with the start command, if it is down.

Camera logins (P3-02): `.venv/Scripts/python -m tools.import_cameras_db` copies the cameras in
`secrets/cameras.enc` into the database as disabled RTSP cameras. Safe to run again. It logs counts only.
The password column is encrypted with the key in `~/.sampati/secret.key`; the vision role cannot read it.

Camera wizard (P3-01): sign in as an Owner or Admin, open Cameras, then Add a camera. "Find cameras on this network" lists what answers (no login is sent). The test connects to the sub stream, finds the stream path when it is left empty (D54), and shows one picture that is not saved. Saving needs the privacy tick. The test timeout is the setting `camera.test_timeout_seconds`.

First login: `.venv/Scripts/python -m backend.app.modules.access.cli create-owner --username NAME` asks for
the password. Add `SAMPATI_JWT_SECRET=<long random text>` to `local/dev.env` (new files get one from
`tools/dev_env.py`); without it the app uses a random secret and logins end on restart. To reset the dev database, run
`docker compose -f infra/compose.dev.yml --env-file local/dev.env down -v`.

Telegram alerts: put `SAMPATI_TELEGRAM_BOT_TOKEN` and `SAMPATI_TELEGRAM_CHAT_ID` in `local/dev.env` (never in git);
`SAMPATI_PUBLIC_URL` sets the base of the links in messages (default `http://127.0.0.1:8000`; `tools/start.py` uses the port it was started with, and with `--lan` this PC's network address). Cleared messages are off unless `alert.telegram_send_cleared` is on. Switch off with the
setting `alert.telegram_enabled`. See DECISIONS D39.

WhatsApp alerts (official Cloud API): fill in `SAMPATI_WHATSAPP_TOKEN`, `SAMPATI_WHATSAPP_PHONE_NUMBER_ID` and `SAMPATI_WHATSAPP_TO` in
`local/dev.env`, restart, then switch it on in Settings, tab Alerts. It stays locked until then. Steps and the message template:
`docs/START_HERE.md` section 5. See DECISIONS D63.

Provider page (Aivaura only, D68): `.venv/Scripts/python -m backend.app.modules.provider.cli create --username NAME` (or `reset`), then
open `/aivaura/`. Features, limits and the Telegram, WhatsApp and Claude details are set there. Steps: `docs/START_HERE.md` section 9.
The AI second look (D70) is the only outside AI. It needs the feature and a Claude key, both set on that page.

Demo data (one site, one file camera, one zone, one rule as published version 1; safe to run again):
`.venv/Scripts/python tools/seed_demo.py`

Incidents: `GET /api/v1/incidents` (filters status, severity, subject_id, date_from, date_to; paging), `GET /{id}`,
`POST /{id}/acknowledge`, `/resolve`, `/mark` (body `{"mark": "real|false_alert|unsure"}`); changes accept an
`Idempotency-Key` header. Permissions `incidents.view` (Owner, Admin, Supervisor, Viewer) and `incidents.act`
(Owner, Admin, Supervisor).
Live channel: `GET /api/v1/live` is Server-Sent Events (events `incident`, `zone_state`, `camera_health`, each
`{kind, id, site_id}`; a comment line every 15 s). Token in the `token` query parameter or the Authorization header.
Event tables are defined once in `contracts/db/tables.py`; a third database role `sampati_vision` (password
`SAMPATI_VISION_PASSWORD` in `local/dev.env`, added by `tools/dev_env.py`) is made by migration 0006 if missing.

Vision service (reads the published setup, writes zone samples, state and health periods, incidents with a head-blurred
snapshot under `local/media/<site>/<date>/`, and a watermark per camera). Needs the `backend` extra installed (database
driver) and the dev database up: `.venv/Scripts/python -m vision.service --once-file` plays each file camera once and
exits; without `--once-file` it keeps polling for a newer published version (setting `vision.config_poll_seconds`, default 5) and swaps zones and rules without a restart;
`--loop` replays the clips. `rtsp` cameras are read from go2rtc at `rtsp://127.0.0.1:8554/<camera id>` (`SAMPATI_VISION_GO2RTC_HOST`, `SAMPATI_VISION_GO2RTC_RTSP_PORT`; no login) and are left out by `--once-file`. Env: `SAMPATI_DB_*`, `SAMPATI_VISION_USER`/`PASSWORD`, `SAMPATI_MEDIA_DIR` (default `local/media`).

Live video (P3-04): go2rtc 1.11.0 is the only reader of each camera. Put `go2rtc.exe` in `local/bin/` (git-ignored; see
DECISIONS D31 for the source and checksum). `tools/start.py` writes `local/go2rtc.yaml` (holds camera logins, git-ignored,
never printed) with `.venv/Scripts/python -m tools.go2rtc_config` and starts go2rtc on 127.0.0.1 only (API 1984,
RTSP 8554, WebRTC 8555) before vision; without the binary it skips with one line. The Live screen reads video through
the API at `WS /api/v1/cameras/{id}/live` (login and `cameras.view`; no transcoding). Browsers that cannot play H.265
are asked to get H.264 set on the camera's sub stream. `SAMPATI_GO2RTC_API` (default `127.0.0.1:1984`) moves the
relay target.

Settings: every adjustable value is declared in `backend/app/core/registry_defs.py` with its label and help in
`backend/app/modules/settings/lang/en.json`. API: `GET/PUT/DELETE /api/v1/settings` (see `docs/SETTINGS.md`).

Browser test (Phase 2 gate, D29): needs the dev database up, `pnpm -C frontend build` done, the staged clip
`tests/clips/Office_floor_sub_20261218T101443Z.mp4` present (cut by `python -m tools.make_e2e_clip`) and chromium
(`pnpm -C frontend exec playwright install chromium`). Run `pnpm -C frontend e2e`: it builds the screens, makes database `sampati_e2e`,
plays the clip, starts the API with `SAMPATI_SERVE_UI=1` (serves `frontend/out` at `/`), logs in with the login in
git-ignored `local/e2e.json`, acknowledges the incident and saves `docs/benchmarks/phase2-today.png`.
Not part of `tools/check.py` (slow).

## Training pictures

Owner only (D48). On Training, make a collection: a camera and how long to collect (from now, past footage is not available), or no camera to upload your own JPEG or PNG pictures. Mark each person Yes, No or Can't tell per safety kit item (keys 1, 2, 3, arrows, S), then Check now to see how good the safety kit check is and Use the best level. Pictures are not blurred, stay in `local/training/`, are deleted after `training.keep_days` (30) and every view and download is audited. Download gives a zip with `labels.json` and `coco.json`.

Training trial (not used by live vision): make `local/train-venv` (`py -3.12 -m venv local/train-venv`, then PyTorch from the official index, see D48), then `local/train-venv/Scripts/python tools/train_kit.py --zip sampati-training.zip`; `.venv/Scripts/python tools/train_kit.py --zip ... --baseline` first measures the current model on the same pictures. `--smoke` checks the pipeline on made-up pictures.

## Checks

```
.venv/Scripts/python tools/check.py
```

Runs ruff, mypy, import-linter, pytest and the licence check. Prints failures only
and exits non-zero if any check fails.

## Re-exporting the detection model

PyTorch never enters the app (D4). The ONNX files are made in a separate environment:

```
py -3.12 -m venv .venv-export
.venv-export/Scripts/python -m pip install -r tools/requirements-export.txt
.venv-export/Scripts/python -m tools.export_model        # models/rfdetr-{nano,small}.onnx + models/manifest.json
.venv-export/Scripts/python -m tools.fetch_test_clip     # tests/clips/people-walking.mp4
.venv-export/Scripts/python -m tools.make_reference      # tests/fixtures/rfdetr_reference_<size>.json
.venv-export/Scripts/python -m pytest tools/tests/test_export_parity.py
```

The `.onnx` files and the clip are gitignored. `models/manifest.json` and the fixtures are
committed. Never install `rfdetr[plus]` (banned licence). If Python cannot download the
checkpoints (TLS errors), fetch them with curl into `.venv-export/weights/` as
`rf-detr-nano.pth` and `rf-detr-small.pth` (URLs in rfdetr `assets/model_weights.py`);
the export uses them when present.

