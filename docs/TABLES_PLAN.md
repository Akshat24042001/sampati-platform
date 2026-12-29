# Restaurant tables: build plan (29 December 2026, proposed, waiting for Akshat's go-ahead)

Goal: every table shows Free, Seated or To clear, with times, and an alert when guests have left and nobody has
come to clear it. Good enough to demo on the client's own recorded video.

Not in this plan: "guest not attended" (staff must be told apart from guests), number of guests per table, footfall,
several outlets, billing link. Nothing here identifies a guest or a waiter, or scores a waiter (blueprint 1.3).

## How it works

A table is a zone marked "This is a table", drawn around the table and its chairs. The people count of that zone
already exists. A new small part, `TableWatch`, turns the count into a story:

| From | To | When |
|---|---|---|
| Free | Seated | Somebody has been there for 2 min. The start time is set back to when they came |
| Seated | To clear | Nobody there for 2 min. The leaving time is set back to when they were last seen |
| To clear | Free | Somebody came for at least 15 s and went away again: taken as clearing |
| To clear | Seated | Somebody stays 2 min: new guests. The table is recorded as "not seen cleared" |
| Any | Can't see | The camera cannot see the table |

- A waiter walking past or serving does not start a visit. A guest who goes to wash hands and is back within 2 min
  does not end one.
- Can't see is never Free. A gap up to 5 min is bridged. After a longer gap the visit is closed as "not fully seen"
  and left out of the averages.
- All four times above are settings, not fixed numbers. The values are first guesses, to be tuned on real video.

## Where it can be wrong

| Case | What happens | Answer |
|---|---|---|
| Waiter only picks up the bill, plates stay | Table wrongly shown as cleared | The plates check, step 4 |
| Cleaning takes over 2 min | Looks like new guests | Tune the time on their video |
| Two tables close together | Guests counted at the wrong table | Camera from above; draw tight; test feet against body counting |
| Guests hidden behind others | Visit ends too early | Small model; choose the camera with care |

Alert words before step 4: "Guests left Table 6 7 min ago and nobody has come to clear it." Not "Table 6 is dirty",
because dirt is not what was checked.

## Steps

Each step is useful by itself and ends with `python tools/check.py` passing. One light step at a time: this PC crashes
under heavy load.

### Before starting
Commit the work of 28 December. The repository has about 220 changed files not committed, and this plan touches
some of the same ones.

### Step 1. Table story, no screens
- `contracts/vision.py`: add `table` to the zone kinds; `read_kind` keeps it. `zones/kinds.py` must also keep it when a
  zone is saved or a version is undone: today it knows only watch and ignore.
- New `vision/tables/watch.py`: `TableWatch`, plain logic with time from the frames, no database.
- `tools/run_clip.py`: print the visits of a clip. New `tools/score_tables.py`: compare them with a hand-made list.
- Tests: each row of the first table, bill pick-up, hand wash, camera lost in the middle, short and long gap.
- **Proof:** a staged clip in the office, 15 to 20 min: sit, one person steps out and returns, leave, plates stay,
  somebody clears. Then restaurant video.
- **Gate:** at least 9 of 10 visits found, start and end within 1 min. If it fails on the restaurant video, stop and fix
  the zones or the camera before building screens.

### Step 2. Save visits, and the alert
- Table `table_visits` in `contracts/db/tables.py`, migration 0028: zone, seated, left and cleared times, how it was
  cleared, fully seen or not. No person and no picture.
- `vision/store.py`: open, update and close a visit. After a restart an open visit goes on if the gap is short.
- `vision/camera_runner.py`: feed `TableWatch` from the zone counts. The catch-up writes no visits in this version:
  time while Sampati was off is a gap.
- New measure `table_to_clear_minutes`: minutes since the guests left, 0 when Free or Seated, Unknown when not seen.
- Rule starting point "Table not cleared": more than 5 min, medium. **Its quiet time must be 0**, or the site's normal
  quiet time would hide the next dirty table as a repeat.
- Also: `rules/schemas.py`, `insights/service.py` (alert kind), alert wording in the 12 languages, settings `tables.*` in
  the registry and `docs/SETTINGS.md`.
- **Proof:** the staged clip gives one correct alert, by the clock, on a throwaway database.

### Step 3. Tables screen
- Backend module `tables`: tables now, visits of a day, numbers for a date range. Follows each person's camera limit.
- Feature `tables` in `features/catalog.py`, so it is off for factory clients. Vision checks the signed list too.
- Zones screen: a "This is a table" switch.
- New **Tables** page, three parts:
  1. **Now:** a tile per table: Free, Seated 34 min, To clear 4 min, Can't see.
  2. **Day:** a timeline per table.
  3. **Numbers:** visits, average stay, average time to clear, busiest hours. Says how many visits were left out as
     not fully seen.
- **Proof:** looked at in the browser, desktop and phone, with the staged clip.

**The demo can be shown after step 3.**

### Step 4. Plates check
Runs only while a table is To clear, a few times a minute, on the picture of that table alone. Try these on the same
pictures, then build only the winner:

| Way | For | Against |
|---|---|---|
| Model already running (RF-DETR), on the table cut-out | Fast, free; COCO has cup, bowl, bottle, glass, cutlery | COCO has no plate or thali class |
| Grounding DINO, already used for the safety kit | Any words: plate, glass, food | 0.5 to 1.9 s a call; accuracy for these words not known |
| Compare with a picture of the clean table | No model; works for thali and leftovers | Light, moved chairs, menus and decorations |

- Needs about 100 table pictures, half dirty and half clean, marked by hand, from their camera. They may need the main
  stream: on the small stream a plate can be only a few pixels.
- **Gate:** at least 9 of 10 dirty tables found and at most 1 in 20 clean tables called dirty. If none passes, keep step 3
  as it is and say so to the client.
- After this: plates still there keeps the table To clear even if somebody came. Not sure stays "not sure", never clean.

### Step 5. Demo
- Run the client's video on a separate throwaway database, so the Tables page is full of their own tables. Check first
  how `file` cameras are timed: a file may play faster than real time.
- Write the demo script beside `docs/DEMO.md`. Update `FEATURES.md`, `SALES_GUIDE.md`, `DECISIONS.md` (D72) and
  `PROGRESS.md`.

## Needed from the client
1. 1 to 2 busy hours from one camera that sees 4 to 6 tables, ideally from above, main stream quality. With their
   written permission to use it for testing and the demo.
2. A picture of the same tables empty and clean.
3. How many tables and cameras, and whether waiters wear a uniform (for "guest not attended" later).

## Fit with solution packs
`docs/PACKS_PLAN.md` is not needed first. When it is built, "Table not cleared" becomes one use case of the Restaurant
pack.
