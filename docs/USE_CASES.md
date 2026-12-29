# Use case plan (25 December 2026)

The 46 use cases on the website, ordered by how many factories need them, how much is at stake and how
reliable a camera can be. Phase 2 is built except speeding, and not yet proven on real footage. Phases 3
and 4 are not built. No accuracy figure is promised before it is
measured on real footage.

## Phase 1: works today, only needs setting up
Uses person detection, zones, hours and permits.

| # | Use case | How |
|---|---|---|
| 1 | Camera not working | Camera alert switch on Settings (built 25 Dec) |
| 2 | Night entry | Nobody allowed, set to night hours |
| 3 | Chemical store | Nobody allowed, only when no permit is open |
| 4 | Inside machine fence | Nobody allowed inside the fence |
| 5 | Gate post empty | Must be staffed |
| 6 | Operator missing | Must be staffed at the machine |
| 7 | Boiler unattended | Must be staffed. It cannot tell if the boiler is running |
| 8 | Working alone | No working alone |
| 9 | Person down | No movement. It cannot tell that someone fell |
| 10 | Room people limit | Too many people |
| 11 | Boundary wall | Nobody allowed on the wall, night hours |
| 12 | Scrap yard theft | Nobody allowed in the yard, night hours |
| 13 | Diesel tank | Nobody allowed near the tank. It does not watch trucks |
| 14 | Conveyor crossing | Nobody allowed on the belt area |
| 15 | Roof work | Nobody allowed, only when no permit is open |
| 16 | Panel room permit | Nobody allowed, only when no permit is open |
| 17 | Tank entry | Entry rule plus Must be staffed outside |
| 18 | Tanker unloading | Must be staffed in unloading hours. It does not see the tanker |
| 19 | Weighbridge check | Nobody allowed on the weighbridge |

## Partly there


| # | Use case | How |
|---|---|---|
| 20 | Helmet and vest | Built, in testing. Needs pictures from the site |
| 21 | Under hanging load | Only a fixed area. It does not follow the crane |

## Phase 2: vehicles and animals
Built 25 December (speeding is not). Uses the same RF-DETR run as people, so no new model. First check on 6 Pexels
photos (25 December), not on site cameras: cows and dog 3 of 3 with both models; a close lorry found by
both; a painted truck found only by Small (score 0.52); a loaded flatbed missed by both. **Use the Small
model on cameras that watch vehicles.** Sees car, motorcycle, bus, truck, cat, dog, horse,
sheep and cow. No forklift, bird or monkey. Rules: "Person near vehicle", "Vehicle waiting",
"Stray animal". A driver in the cab is left out; somebody on foot in front of a truck counts.

| # | Use case | How |
|---|---|---|
| 22 | Truck and people | Person and vehicle in one area |
| 23 | Truck waiting | Vehicle stays in the bay too long |
| 24 | Stray animals | Dog, cow or bird in an area |
| 25 | Gate vehicle register | Vehicle in and out times. No number plate |
| 26 | Speeding in plant | Needs distance marking per camera, do last |

## Phase 3: something changed in an area
Compares the area with how it normally looks and how long it stays different. Light changes and shadows are the main risk.

| # | Use case | How |
|---|---|---|
| 27 | Blocked fire exit | Something stays in a marked area |
| 28 | Goods left outside | Same |
| 29 | Material pile up | Same |
| 30 | Unsafe stacking | Something above a marked line |
| 31 | Shutter left open | Door area looks open for too long |
| 32 | Cold room door | Same |
| 33 | Line stopped | Belt area stops moving |
| 34 | Conveyor jam | Things stop or build up on the belt |

## Phase 4: needs its own trained model
Needs pictures from client sites with their permission, and only commercially usable data and code (no AGPL or GPL).

| # | Use case | How |
|---|---|---|
| 35 | Forklift near people | Forklift model |
| 36 | Smoke in godown | Smoke and flame model. An extra early alert beside the fire alarm, not a replacement |
| 37 | Hot work watch | Sparks or smoke after a permit |
| 38 | Chimney smoke | Dark smoke |
| 39 | Loading count | Count bags or cartons over a line |
| 40 | Output count | Count items over a line |
| 41 | Head cover and gloves | Small items, needs a close camera |
| 42 | Clean room entry | Gown check, close camera |
| 43 | Hand wash | Action recognition, hard |
| 44 | Spill on floor | Hard, many false alerts likely |
| 45 | Tank overflow | Level or liquid check |
| 46 | Contractor headcount | Counting each person once at one gate, not a face check |

## How each one is accepted
1. Record real footage from the client's camera, day and night.
2. Mark every real event by hand.
3. Run Sampati on it and count events caught and false alerts (`tools/score.py`).
4. Proposed bar, to agree with the client: at least 9 of 10 real events caught and at most 1 false alert per
   camera per day. Below that it stays marked "in testing".

## Order of work
1. Phase 1: a ready set-up for each case (template with name, hours and priority), then check on site footage.
2. Phase 2: vehicle and animal detection, then person near vehicle, waiting time, animals.
3. Phase 3: the "something stays here" measure, fire exit first.
4. Phase 4: forklift first, then smoke and flame as an extra early alert beside the fire alarm.

## Website to correct
The website describes alerts on WhatsApp and features such as smoke and flame detection. WhatsApp
is built (D63) but not yet tried with a real WhatsApp Business account, the Phase 3 and 4 cases are not built, and Phase 2 is not yet proven on site.
