# Progress

## Current phase
Phase 2: Core in progress (P2-01, P2-02 done). Phase 1 gate passed (tag `phase-1`). P1-14 stays [~] (recorder part needs the recorder login).

## Last done (18 December 2026)
- P2-01 and P2-02 built (not committed yet): dev Postgres 18.7 in `infra/compose.dev.yml`, `tools/dev_env.py`, async SQLAlchemy, Alembic with `sites` migration (up and down verified), core config, errors, reply envelope, JSON logs with correlation id, paging, `/api/v1/health`. Tests in `backend/tests`. `tools/check.py`: CHECK OK.
- P1-01 to P1-12 built, checked and committed. P1-14 camera part done. `tools/check.py`: CHECK OK.
- Benchmark (`docs/benchmarks/2026-12-18-detector.md`): Nano on CUDA 38.9 ms per check, OpenVINO on CPU 95.5, CPU 164.1. Target 15 ms missed everywhere.
- Staged people clip (Office floor, 10 min). Accuracy at shipped defaults (2 checks/s, 3 s smoothing): 57 of 60 blocks (95.0%), PASS (`docs/benchmarks/2026-12-18-gate-accuracy.md`). Counts committed in `tests/clips/gate_people/*.csv`.
- Reviewer (Opus): PASS WITH CONDITIONS. Conditions closed: D22 (room-only truth, AI count accepted by Akshat), D23 (NVIDIA box standard, default 2 checks/s with 5 for danger zones, R9 and blueprint 2.4 updated), re-score at defaults, `run_clip` keeps an existing hand count, A3 reworded to match the code.
- Settings design (`docs/SETTINGS.md`) has an "i" help icon on every value. New task P3-09: preprocessing on the graphics card.

## Next task
P2-03 (see `docs/TASKS.md`).

## Blockers
- Recorder view-only login in `.env` for the recorder part of P1-14.
- Use `.venv/Scripts/python` (3.12).

## Resuming in a new session or account
- Same PC: open this folder, read this file, then the next task. Everything is committed on `main`.
- Not in git (rebuild if missing): `.venv` (`py -3.12 -m venv .venv` then `pip install -e ".[dev,backend]"`; dev database: README "Backend dev start"), `.venv-export` (`tools/requirements-export.txt`), models (`tools/export_model.py`), test clips (`tools/fetch_test_clip.py`, `tools/record_clip.py`).
- Camera logins: encrypted in `secrets/cameras.enc`, key in `~/.sampati/secret.key` on this PC only. On another PC run `tools/import_cameras.py` again.
- Rule: cam-era is used only for camera addresses and logins (DECISIONS D14).
