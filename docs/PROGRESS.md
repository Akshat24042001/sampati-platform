# Progress

## Current phase
Phase 1: Proof. Approved by Akshat on 18 December 2026 (DECISIONS D17).

## Last done (18 December 2026)
- Copied CLAUDE.md, PROMPT.md, `.claude/` and `docs/` from Downloads into this repo.
- Checked this PC (DECISIONS D2) and package versions (D1).
- Wrote SPEC, DECISIONS, TASKS, PROGRESS.
- Added offline and power-cut recovery: BLUEPRINT 3.5, SPEC R52 to R62, DECISIONS D13 to D16, tasks P1-14, P3-08, P5-06 to P5-08.
- P1-01 done: `.venv/Scripts/python tools/check.py` gives `CHECK OK: 6 checks passed`, 12 tests. Licence check also fails on GPL written in words and on unknown licences.
- P1-02 done: `contracts/vision.py`, 27 tests, check OK. Positions in 0 to 1 coordinates, Unknown can never hold a count (D18).
- P1-03 done: video source, 45 tests, check OK. Unreachable camera gives up in about the open timeout (2 s set, 2.1 s seen). A stall after connecting is not tested yet; added to P1-14.
- Took camera addresses only from cam-era (nothing else, D14): 5 cameras reachable, recorder likely at 192.168.1.200 (not logged in).

## Next task
P1-04 Model export tool.

## Blockers
- Recorder view-only login needed in `.env` for the recorder part of P1-14.
- No UPS on site: power cuts take cameras and recorder down too (D17).
- Hand count of the office clip for the Phase 1 gate (SPEC section 4).
- Use `.venv/Scripts/python` (Python 3.12). When `backend/` is created, add it to `root_packages` in `.importlinter`.
- Docker Desktop is not running; needed from Phase 2.
- Open questions for Akshat: SPEC section 4.
