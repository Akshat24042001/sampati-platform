# Use case library: plan (29 December 2026, part 1 built, see D73)

Goal: Akshat adds a use case (restaurant, road, factory, staff areas, anything) from `/aivaura/`, without a
developer, and gives it to one client or many.

## The idea

A use case is saved as **data**, not code. The software only holds a few general **checks**. Every client gets the
same software. **The use case is what is sold and switched**, not the industry (Akshat, 29 December). A pack is only a
shortcut that ticks several use cases at once; it has no meaning after that.

| Layer | What it is | Who changes it |
|---|---|---|
| Check | A general ability: count people, find a thing, answer a question | Developer, rarely |
| Use case | One check plus words, limits, hours, priority, help text | Akshat, on `/aivaura/` |
| Pack | A group of use cases, for example Restaurant | Akshat, on `/aivaura/` |
| Client's list | Which use cases this client has, on how many cameras each | Akshat, signed as today (D68) |
| Live rule | A use case placed on a zone of a real camera | Akshat or the client's admin |

Code asks only "does this client have use case X". It never asks "is this a restaurant".

## The checks

| Check | State | Examples |
|---|---|---|
| People in an area: none, too few, too many, too long | exists | Counter empty, queue too long, kitchen after hours |
| Not moving | exists | Person down |
| Vehicles, animals, person near vehicle | exists | Wrong parking, vehicle waiting, dog in kitchen |
| Something missing on a person | exists, Preview | Chef cap, apron, gloves, helmet |
| **Find a thing by its name** | new | Bin bag at the back door, trolley in the aisle, cylinder in the wrong place |
| **Ask a question about the area** | new, needs a Claude key | Is this table dirty? Is the shutter open? |
| **Count across a line, with direction** | new | Footfall, vehicles in and out, wrong side driving |

- *Find a thing* uses Grounding DINO tiny, already on the PC for the safety kit (D38). No charge per check. Measured
  0.5 to 1.9 s a call on the RTX 3050, so it suits things that stay, not things that pass. Accuracy for new words is
  not measured. One model run is shared by all cameras, so spots per PC must be measured and capped.
- *Ask a question* extends `ai_look`. Yes, no or cannot tell; cannot tell is Unknown, never No. About Rs 0.03 a
  question (calculated, not measured). Once a minute for 12 hours is 720 questions a day, about Rs 650 a month for
  each spot; every 5 minutes is about Rs 130. A picture leaves the site, so the client must agree in writing, heads
  are blurred, and only the zone is sent. A daily limit in rupees stops it.
- Not for safety-critical use on its own: *Ask a question* depends on the internet.

Still a development job each time: number plates, speed, falls, hand wash steps, counting cartons, smoke and flame.
Out by rule (blueprint 1.3): face recognition, attendance, scores for a person. The staff pack stays at area level.

## Screens on `/aivaura/`

1. **Library**: packs and use cases. Add, copy, edit, retire.
2. **Add a use case**: pick a check, fill the sentence, name it, set hours and priority, choose packs.
3. **Try it**: run it on one picture from a real camera, before saving.
4. **This client**: tick use cases, set how many cameras each may run on, choose which tabs the client sees, and
   keep the agreed price beside each one. Prices are private to Aivaura and never sent to a client's screen.
5. **Quiet trial**: a new use case runs on the client's cameras but only Aivaura sees its alerts. Akshat marks them
   right or wrong, sees the score, then makes it live.

The client sees only the use cases they have, in Rules, as ready choices. Setting one up still needs a zone drawn on
their camera: that depends on the place and cannot come in a pack.

## Selling by use case: what must be closed

- **Rules must be tied to a bought use case.** Today a client with Rules on "See and change" can build any rule from
  any check, so they could make an unsold use case for free. The client picks from the use cases they have and may
  change only the zone, times and limits. The free rule builder stays for Aivaura. The API and vision both check it.
  Built: vision checks the use case and its meaning, the API also counts the cameras.
- **Cameras are counted for each use case**, because that is what costs work and computer power.
- **Tabs follow use cases.** No safety kit use case, no Safety kit tab. The switches of D68 stay for the rest.
- Camera stopped and camera blocked belong to every site and are never sold apart: without them, silence looks safe.
- Rules a site already has are kept and go on. They are not matched to use cases: the client can move them and change their
  times, not what they watch for.

## Reaching many clients

Each client has their own PC, and `/aivaura/` works on that PC only.

- **Stage 1:** export the library as a signed file and import it on the client's PC, over the VPN or on site.
- **Stage 2, at about three clients:** one Aivaura console online. Each client PC asks it for its signed list and
  library. The PC calls out, nothing is opened to the internet, no video or pictures are sent. If the console is
  down, the site carries on with what it has.

## Technical points to settle in the build

- `site_feature_sets.body` is `String(4000)`: too short for a list of many use cases. Move to `Text`, and sign the
  ids of the use cases with their camera limits. Prices are not part of the signed list.
- The site's signing key comes from each site's provider password. The library needs one Aivaura publisher key, with
  only its public half in the software.
- Rules get `use_case_id`. No version is needed: what a use case watches for cannot change after saving, and other edits
  count for new rules only.
- Switching a use case off switches its rules off, at once. An end date never does (D68).
- The ten rule templates in `frontend/src/features/rules/sentence.ts` stay for Aivaura and for sites without use cases.
- A use case has a name and message in English; other languages are optional and fall back to English.
- Every change is audited. Vision checks the signed list itself, as it does for the safety kit.

## Order of work

1. **Done.** Library, add and edit screens, client switches with camera counts, rules tied to use cases, on the checks that exist. Starter packs: Factory, Godown,
   Restaurant, Shop, Office and staff areas, Bank, Road and parking.
2. Try it, and Quiet trial.
3. Find a thing by its name.
4. Signed export and import.
5. Ask a question about the area.
6. Count across a line.
7. Online console.

Each step can be used by itself. Accepted when: a new use case is made on the screen, switched on for a client, drawn
on a zone and raises a correct alert, with no code change and no restart.
