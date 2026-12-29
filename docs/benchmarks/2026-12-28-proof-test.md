# Proof test, 28 December 2026

How well does Sampati track people, and where does it fail? Videos were played through Sampati's own code (health, tracking, zones, rules) with test areas and rules. The results were checked against hand-made labels where they exist, and otherwise by looking at the pictures. The live app, its database and Telegram were not used.

## The short answer

- **Entering a "nobody allowed" area was the biggest hole, and it is fixed.** Of people who stayed 1 second or longer, Sampati alerted on 11 of 84 before and 57 of 76 now. The middle delay fell from about 5.8 s to about 1 s. False alerts: 1 in 97.
- **The ready-made "Nobody allowed" rule was too slow, and is changed.** It waited 5 seconds by itself, so it missed anybody who was quicker. Since 29 December it waits 1 second. Rules saved before keep their own time.
- **Rooms are reliable.** In 10 minutes of the office with a hand count, nobody was missed and nobody was invented. In 10 empty minutes there were no false people.
- **Crowds are undercounted.** Nano found 79% of the people in two busy rooms, Small 90%.
- **Far and thermal cameras are not safe for "nobody here" rules.** Sampati said "empty" while people were there.
- **This PC cannot take all five cameras at once.** Three were perfect. With five, four of them lost a third to half of their pictures.

## What was tested

| Video | Length | Checked against |
|---|---|---|
| CAVIAR, 27 clips of a lobby: walking, meeting, fighting, falling | 17 min | labels made by hand by a university team |
| MEVA, 8 fixed CCTV cameras: lobby, waiting room, dim hall, door, truck, yard, 2 thermal | 40 min | by eye |
| Office floor, 18 December, two recordings | 20 min | hand count for one, by eye for the other |
| The five office cameras, 28 December evening | 4 of 6 min, 1 of 78 s | by eye |

"By eye" means Claude looked at chosen moments, not at every second.

## Results

### 1. Nobody allowed (CAVIAR, four areas, Nano, 2 checks a second)

People alerted on, by how long they stayed:

| Stay | Before | Now | Now, rule waits 1 s | Now, rule waits 5 s |
|---|---|---|---|---|
| under 1 s | 0 of 14 | 6 of 15 | 2 of 15 | 0 of 14 |
| 1 to 2 s | 0 of 24 | 12 of 20 | 7 of 22 | 1 of 28 |
| 2 to 3 s | 0 of 25 | 16 of 22 | 15 of 24 | 1 of 26 |
| 3 to 5 s | 1 of 17 | 15 of 18 | 15 of 18 | 1 of 16 |
| 5 to 10 s | 7 of 14 | 10 of 12 | 10 of 12 | 8 of 12 |
| over 10 s | 3 of 4 | 4 of 4 | 4 of 4 | 3 of 4 |
| False alerts | 0 of 31 | 1 of 97 | 0 of 81 | 5 of 26 |

The first two result columns use a rule with no wait. The totals differ a little because an entry right after another alert is left out. The five "false" alerts in the last column all came 13.7 s after the start of a clip, so they belong to the start-up seconds. They were not looked at by eye. A late alert, after the person left, also counts as false here.

On the MEVA door clip two people walk through. Before: one alert, 7 s late, and none at all with the 5 s wait. Now: both within 2 s, and one of the two with the 5 s wait.

### 2. Counting

| Scene | People there | Nano | Small |
|---|---|---|---|
| Busy lobby, 8 moments | 99 | 81 | 88 |
| Waiting room, 4 moments | 46 | 34 | 42 |
| Far yard, 6 moments | 22 | 9 | 17 |

Counts are too low, almost never too high. On CAVIAR the share of people counted rose from 67.3% to 79.7%. The price: counts with nobody there rose from 12 of 548 to 25 of 662, mostly the same few pieces of furniture.

Office, 60 blocks of 10 s: 56 match exactly. The other four are the start-up seconds and three moments when somebody was just walking in or out.

### 3. Somebody down

People lying on the floor in the open were found well (scores 0.84 to 0.91). A "No movement" rule of 5 s fired in all three clips where a person stays down, about 5 to 7 s after they stopped. The ready-made rule waits 30 s, longer than these clips, so it is not proven here. The rule cannot tell a person who collapsed from one who sits still: it also fired for people waiting on a bench or reading.

### 4. Vehicles

Clearly visible cars and trucks were found. A car mostly hidden behind a truck was missed. "Person near a vehicle" does not measure distance: anyone in the same area as any vehicle counts, even a parked one several metres away.

### 5. The five office cameras

| Streams at once | Usable pictures a second (25 is full) | Longest gap |
|---|---|---|
| 1 | 25 | none |
| 3 | 25 each | none |
| 5, for 23 s | 25 on one, 12 to 17 on the others | 3.9 s |
| 5, for 6 min | 1.3 to 2.9 on the four that kept running | 31.6 s |

Street side stopped sending after 53 s of the long run and worked when tried alone. In the 6 minutes, other work was running on the PC. The PC is on Wi-Fi (signal 76%) and the cameras sometimes took up to 0.7 s to answer, so the network is the likely cause, not proven. Where pictures arrived, detection was right: two seated people found, three empty views at 0. Where they did not, Sampati said "Can't see", never "empty".

The clocks on the Entrance and Office floor cameras show February 1970.

## What was fixed (D71)

1. "More than" rules use the newest count instead of one held back for the screens.
2. The settings "How sure to start following someone", "Overlap needed between pictures" and "Faster checking this zone needs" were on Settings but did nothing. They work now.
3. The start score is 0.6 instead of 0.7, and a sure person counts from the first check, so somebody running is counted.
4. The ready-made "Nobody allowed" rule waits 1 s instead of 5 s.

## What does not work, and what to do

| Problem | What to do |
|---|---|
| "Nobody allowed" rules saved before 29 December still wait 5 s | Open the rule and set the wait to 1 s |
| False "nobody here" on far and thermal views (3 on the yard, 1 on thermal with Nano) | No "must be staffed" rule on such views. Small fixed the yard, not the thermal one |
| Crowds undercounted | Use Small for busy areas, and leave a margin in "too many people" rules |
| Furniture taken for a person now and then | Draw an Ignore area over it. Small did this more often than Nano |
| A person seen through glass counts | Draw the area only over the room's floor |
| "Person near a vehicle" ignores distance | Draw a small area just where vehicles move |
| Five cameras lose pictures on this PC | Use a network cable, then measure again |
| Settings that still do nothing, seen only by Aivaura's login: `camera.enabled`, `camera.source`, `camera.detection_stream`, `live.stream`, `live.pause_off_screen`, `detect.runtime`, `detect.batch_cameras`, `zone.min_people`, `zone.max_people`, `count.partly_seen`, `access.session_minutes`, `access.support_enabled`, `access.support_hours` | Connect or remove them |

## Not tested

The running app with these changes, real Telegram messages from it, night outdoors, rain, safety kit, animals, the five cameras over many hours, and a factory floor.

## Video credits

- CAVIAR: EC Funded CAVIAR project/IST 2001 37540, http://homepages.inf.ed.ac.uk/rbf/CAVIAR/ (CC BY-SA).
- MEVA: https://mevadata.org, CC BY 4.0. Boxes and captions were added to the pictures in `2026-12-28-proof-test.jpg`.
