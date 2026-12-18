# Sampati

## Setup (Windows, Python 3.12 required)

```
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
cp .env.example .env
```

## Backend dev start

```
.venv/Scripts/python -m pip install -e ".[dev,backend]"
.venv/Scripts/python tools/dev_env.py        # makes local/dev.env with random passwords, once
docker compose -f infra/compose.dev.yml --env-file local/dev.env up -d
.venv/Scripts/python -m alembic -c backend/alembic.ini upgrade head
.venv/Scripts/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

The database listens on 127.0.0.1:5433 only. Migrations run as `sampati_owner`; the app uses
`sampati_app` (data rights only). Database tests make a throwaway database on this server and
fail, with the start command, if it is down.

First login: `.venv/Scripts/python -m backend.app.modules.access.cli create-owner --username NAME` asks for
the password. Add `SAMPATI_JWT_SECRET=<long random text>` to `local/dev.env` (new files get one from
`tools/dev_env.py`); without it the app uses a random secret and logins end on restart. To reset the dev database, run
`docker compose -f infra/compose.dev.yml --env-file local/dev.env down -v`.

Demo data (one site, one file camera, one zone, one rule as published version 1; safe to run again):
`.venv/Scripts/python tools/seed_demo.py`

Settings: every adjustable value is declared in `backend/app/core/registry_defs.py` with its label and help in
`backend/app/modules/settings/lang/en.json`. API: `GET/PUT/DELETE /api/v1/settings` (see `docs/SETTINGS.md`).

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

