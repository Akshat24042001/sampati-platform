# Phase 1 gate: accuracy (R16), 2026-12-18

## Clip
- Camera: Office floor (camera id 2), sub stream, HEVC 1920x1080, 25 fps.
- File: `tests/clips/Office_floor_sub_20261218T101443Z.mp4`, 600 s, 14988 packets (the video is not in git).
- Staged: Akshat and others walked, stood and sat in view. Up to 2 people at once in the room.
- Run at the shipped defaults: `python -m tools.run_clip --clip <file> --camera-id 2 --out tests/clips/gate_people` (RF-DETR Nano, CUDA, 2 checks a second, 3 s smoothing). 1153 frames in 171.7 s.
- Earlier run at 5 checks a second and 2 s smoothing kept as `predicted_5cps_2s.csv`.

## Ground truth
- Counted from the 60 middle frames in `tests/clips/gate_people/frames/`, without looking at the predicted counts.
- Counted by Claude (two Sonnet helpers, one per half), not by hand. Claude (Opus) rechecked by eye every block where the count and the prediction differ, and the 8 pictures that changed slightly between the two runs (all still match).
- Akshat handed this check to Claude and accepts it as the Phase 1 evidence (D22).
- Committed: `tests/clips/gate_people/*.csv`. `run_clip` never overwrites an existing `hand_count.csv`.

## Scores (`python -m tools.score`)
| Run | Ground truth | Right | Over | Under | Unknown | Result |
|---|---|---|---|---|---|---|
| Defaults (2/s, 3 s) | People in the room only (`hand_count_room_only.csv`) | 57 of 60 (95.0%) | 1 | 2 | 0 | PASS |
| Defaults (2/s, 3 s) | Everyone visible, including behind glass (`hand_count.csv`) | 46 of 60 (76.7%) | 1 | 13 | 0 | FAIL |
| 5/s, 2 s | People in the room only | 56 of 60 (93.3%) | 1 | 2 | 1 | PASS |
| 5/s, 2 s | Everyone visible | 45 of 60 (75.0%) | 1 | 13 | 1 | FAIL |

## Blocks that differ (defaults run)
| Block | Truth | Predicted | What the frame shows |
|---|---|---|---|
| 012 | 1 | 0 | Top of a head at the bottom edge, very close to the camera. Missed. |
| 039 | 1 | 0 | Person standing in the far right doorway, small and partly behind the door. Missed. |
| 048 | 0 | 1 | Nobody in the middle frame. The 3 s smoothing still holds a person who was leaving. |
| 049 to 059 | 1 (glass) / 0 (room) | 0 | A person in the next room, seen through the glass at the far left edge. Never detected. Only differs under the "everyone visible" truth. |

In the 5/s run, block 000 was also Unknown: the camera had no healthy frames yet at the middle second. That is correct behaviour (never "empty"), scored wrong by rule.

## Reading
- Room-only truth matches real use: zones are drawn inside the room, and areas outside it get an ignore area (R15). Agreed by Akshat (D22). The accuracy gate is passed.
- Real misses in the room: small people far away (block 039) and people cut off at the frame edge (block 012).

## Re-score after the warm-up guard (2026-12-19, P3-03)
The smoother now gives no count until its samples cover a whole window (D30). Same clip and defaults, room-only truth: 56 of 60 (93.3%), Over 1, Under 2, Unknown 1. PASS. The Unknown is block 000: the middle second falls inside the warm-up. Run output kept outside the repo; committed CSVs unchanged.
