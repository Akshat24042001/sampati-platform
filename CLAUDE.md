# Sampati

Local app that reads factory CCTV, watches zones and alerts people. Full design: `docs/BLUEPRINT.md`. Read only the section a task names, not the whole file.

## Start of every session
1. Read `docs/PROGRESS.md`, then the next open task in `docs/TASKS.md`.
2. If `docs/HOUSE_RULES.md` exists, read it once. It wins over the rules below, except "Never".
3. Do that one task. Update PROGRESS. Stop.

## Never
- Let an unhealthy camera produce "empty". Unknown is its own state.
- Add Ultralytics, or any AGPL or GPL package, or RF-DETR sizes other than Nano, Small, Medium, Large.
- Put secrets, or RTSP addresses containing passwords, in code, logs, tests or API replies. Never open `.env`.
- Change recorder settings, guess camera passwords, or open ports to the internet.
- Add face recognition, per-person scores, or anything listed in blueprint 1.3 (zone-level no-movement and the safety kit Preview are allowed there since 22 December 2026).
- Invent a package version, API or benchmark. Check it or say "not verified".
- Claim something works without running it. Show the command and the result.
- Weaken or delete a test to make it pass.

## Code
- Backend: Python, FastAPI async, Pydantic v2, SQLAlchemy 2 async ORM, Alembic for each schema change. No raw SQL.
- Module = router, schemas, service, repository, models, tests. Call other modules only through their service.
- `vision` never imports `backend`. Shared types live in `contracts`.
- Replies: `{"data": x, "error": null}` or `{"data": null, "error": "plain message"}`, with the right status code.
- Frontend: Next.js App Router static export, TypeScript with no `any`, Tailwind, shadcn/ui, TanStack Query. Calls go through `src/lib/api.ts`. API types are generated.
- Login token in memory, refresh token in an httpOnly cookie. Zustand for login state only.
- Every adjustable value goes through the settings registry (blueprint 4.1). No magic numbers.
- Every change to data writes an audit entry in the same transaction.
- All screen text in language files. Plain words. No em-dashes in screen text.
- Files under about 300 lines, functions under about 50. Type hints everywhere. Logging, never print.
- Simplest code that meets the task. No extra features.

## Models and helpers
- Plan mode for design. Normal mode for building.
- `architect` (Opus): design choices, hard bugs. `reviewer` (Opus): gate reviews only.
- `builder` (Sonnet): a task of three or more files. `Explore`, `runner`, `scribe` (Haiku): find, run checks, update notes.
- Change in one or two known files: do it yourself, no helper.
- Same check fails twice: stop, send the exact error to `architect`.
- Give helpers the task ID, file paths and blueprint section. Ask for a summary under 200 words.

## Checks
`python tools/check.py` runs lint, types, import rules and tests, and prints failures only. Run it before calling a task done.

## When compacting
Keep: task ID, files changed, failing checks, decisions. Drop everything else.
