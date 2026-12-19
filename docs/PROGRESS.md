# Progress

## Current phase
Phase 2: Core in progress (P2-01 to P2-07, P2-09, P2-10 done). Phase 1 gate passed (tag `phase-1`). P1-14 stays [~] (recorder part needs the recorder login).

## Last done (18 December 2026)
- P2-01 and P2-02 built (not committed yet): dev Postgres 18.7 in `infra/compose.dev.yml`, `tools/dev_env.py`, async SQLAlchemy, Alembic with `sites` migration (up and down verified), core config, errors, reply envelope, JSON logs with correlation id, paging, `/api/v1/health`. Tests in `backend/tests`. `tools/check.py`: CHECK OK.
- P1-01 to P1-12 built, checked and committed. P1-14 camera part done. `tools/check.py`: CHECK OK.
- Benchmark (`docs/benchmarks/2026-12-18-detector.md`): Nano on CUDA 38.9 ms per check, OpenVINO on CPU 95.5, CPU 164.1. Target 15 ms missed everywhere.
- Staged people clip (Office floor, 10 min). Accuracy at shipped defaults (2 checks/s, 3 s smoothing): 57 of 60 blocks (95.0%), PASS (`docs/benchmarks/2026-12-18-gate-accuracy.md`). Counts committed in `tests/clips/gate_people/*.csv`.
- Reviewer (Opus): PASS WITH CONDITIONS. Conditions closed: D22 (room-only truth, AI count accepted by Akshat), D23 (NVIDIA box standard, default 2 checks/s with 5 for danger zones, R9 and blueprint 2.4 updated), re-score at defaults, `run_clip` keeps an existing hand count, A3 reworded to match the code.
- Settings design (`docs/SETTINGS.md`) has an "i" help icon on every value. New task P3-09: preprocessing on the graphics card.

- P2-13 test part built (not committed, task not ticked, reviewer next): `frontend/e2e/thin_slice.spec.ts` passes (`pnpm -C frontend e2e`, about 40 s), screenshot `docs/benchmarks/phase2-today.png`. Also `tools/e2e_setup.py`, `tools/make_e2e_clip.py`, UI serving `backend/app/core/static_ui.py` (`SAMPATI_SERVE_UI=1`), D29.

- P2-12 done (not committed): Today screen (`frontend/src/features/today`, home after login), open problems with Acknowledge (Idempotency-Key), shift strip (Can't see as grey stripes; time with no record counts as Can't see), trust card (zones we can see, last update), aid-only line, live refresh from /api/v1/live. Backend `GET /api/v1/zones/states` (module `today`): Unknown when no state is recorded or no covering camera is known healthy (SPEC A4). Trust card shows zones seen, not cameras (no camera endpoint yet). Vitest renders components with react-dom/server (no new packages). No screenshot yet (Playwright comes in P2-13). `tools/check.py`: CHECK OK, `pnpm build` OK.
- P2-11 done (not committed): `frontend/` Next 16 static export, Tailwind 4 tokens from ui-reference, self-hosted fonts (D15), hand-written shadcn button/input/label/card, `t()` and `lang/en.json`, `api.ts` (refresh once and retry, envelope unwrap), Zustand auth store (memory only), login page, nav shell, route guard, `tools/export_openapi.py`, generated `api-types.ts`, hex-colour lint rule. TypeScript pinned to 5.9.3 (D1, D28). `tools/check.py` now runs frontend lint, typecheck and test.

## P2-08 done (not committed)
Vision service: `vision/config.py`, `setup_reader.py`, `store.py`, `blur.py`, `camera_runner.py`, `service.py`; `RuleEngine.cleared` added for auto-resolve. Tests: `vision/tests`, `tests/test_vision_service.py` (throwaway DB). Limits: zone changes need a restart (only rules reload); a zone on several cameras is written by its first camera; file cameras only.

## Next task
P2-08 (vision writes to the new tables; migration 0006 and `contracts/db/tables.py` are ready for it)
P2-08 (see `docs/TASKS.md`).

## Blockers
- Recorder view-only login in `.env` for the recorder part of P1-14.
- Use `.venv/Scripts/python` (3.12).

## Resuming in a new session or account
- Same PC: open this folder, read this file, then the next task. Everything is committed on `main`.
- Not in git (rebuild if missing): `.venv` (`py -3.12 -m venv .venv` then `pip install -e ".[dev,backend,vision]"`; dev database: README "Backend dev start"), `.venv-export` (`tools/requirements-export.txt`), models (`tools/export_model.py`), test clips (`tools/fetch_test_clip.py`, `tools/record_clip.py`).
- Camera logins: encrypted in `secrets/cameras.enc`, key in `~/.sampati/secret.key` on this PC only. On another PC run `tools/import_cameras.py` again.
- Rule: cam-era is used only for camera addresses and logins (DECISIONS D14).
- P2-04 and P2-05 built (not committed): `audit_log` (app role INSERT and SELECT only, tested), users, roles (seeded, B 9.1), role_permissions, sessions, Argon2, JWT access token (15 min), rotating refresh cookie, lockout (settings access.lockout_attempts and access.lockout_minutes), `require_permission`, CLI `python -m backend.app.modules.access.cli create-owner --username NAME` (asks the password). Not built: second login step for Owner and Admin (B 9). Dev: run `tools/dev_env.py` again only on a new machine; without `SAMPATI_JWT_SECRET` in `local/dev.env` the app uses a random secret per start.
- P2-03 and P2-06 built (not committed): settings registry (42 keys, labels and help in `lang/en.json`), `setting_values`, effective value rule > zone > camera > site > default with source, settings API with permissions `settings.view` and `settings.edit`, audit with old and new value. Login lockout count and minutes and token lifetimes now come from settings (new key `access.token_minutes`). Cameras (file only), config versions, zones, rules with published versions read-only (service and DB triggers), `tools/seed_demo.py` (idempotent, actor `system:seed`). Migrations 0004 and 0005 applied to the dev DB and seeded. See D25. `tools/check.py`: CHECK OK.
- P2-09 and P2-10 built (not committed), see D27: migration 0006 (event tables, `sampati_vision` role and grants, notify triggers, permissions `incidents.view` and `incidents.act`), `contracts/db/tables.py`, incidents API, live channel (SSE). Dev DB migrated; run `tools/dev_env.py` first on an existing `local/dev.env` to add `SAMPATI_VISION_PASSWORD`. `tools/check.py`: CHECK OK.
- P2-07 done: rule schema (contracts/rules.py), measure plugins, rule engine with cooldown and Unknown reset; schedules always/every_shift only (D in DECISIONS).
- OpenAPI now describes every reply (Envelope[...] response models, errors, live as text/event-stream); frontend TokenReply and AuthUser come from generated types; test `backend/tests/test_openapi_schemas.py`. Not committed.
