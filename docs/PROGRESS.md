# Progress

## Current phase
Phase 1: Proof. All build tasks done. Gate (P1-13) NOT passed yet: see blockers.

## Last done (18 December 2026)
- P1-01 to P1-12 and P1-14 built, checked and committed. `tools/check.py`: CHECK OK.
- Office clip (Office floor, 10 min) recorded and run: the office was empty, so counts were 0 in 59 of 60 blocks (correct, but it cannot test accuracy).
- Benchmark (`docs/benchmarks/2026-12-18-detector.md`): Nano on CUDA 38.9 ms per check (preprocess 21.5, inference 17.3), about 5 cameras at 5 checks/s. Target 15 ms missed. Decode is cheap (about 0.1 CPU-s per camera second).
- Settings design written: `docs/SETTINGS.md` (every adjustable value, levels, defaults, limits, who).
- Findings recorded: D6 (PyAV wheel GPL parts), D19, D20 (cameras HEVC 1080p sub stream, clocks wrong), D21.

## Next task
P1-13 gate: needs a clip with people, then Akshat's hand count, then score and reviewer.

## Blockers
- Accuracy gate needs a 10-minute clip with people moving (staged walk or busy time), then a hand count from `frames/` pictures.
- Speed gate: decide between options in the gate summary (sub stream change, batching, GPU preprocessing, hardware).
- Recorder view-only login in `.env` for the recorder part of P1-14.
- Use `.venv/Scripts/python` (3.12). Add `backend` to `.importlinter` root_packages when it exists.

## Resuming in a new session or account
- Same PC: open this folder, read this file, then the next task. Everything is committed on `main`.
- Not in git (rebuild if missing): `.venv` (`py -3.12 -m venv .venv` then `pip install -e ".[dev]"`), `.venv-export` (`tools/requirements-export.txt`), models (`tools/export_model.py`), test clips (`tools/fetch_test_clip.py`, `tools/record_clip.py`).
- Camera logins: encrypted in `secrets/cameras.enc`, key in `~/.sampati/secret.key` on this PC only. On another PC run `tools/import_cameras.py` again.
- Rule: cam-era is used only for camera addresses and logins (DECISIONS D14).
