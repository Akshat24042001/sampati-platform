# Sampati: what it does today

Written 2026-12-23. Plain list of what is built and working, what is Preview, and what is planned.
For the website, section 3 is a suggested menu and page list built only from sections 1 and 2.

## 1. The app, screen by screen (left menu)

| Menu | What you can do there |
|---|---|
| **Today** | One look at the whole site: open alerts, cameras working (for example "5 of 5"), every zone's state right now, and a timeline for each zone across the day. Hover or tap the timeline to see the exact time a zone changed. |
| **Live** | Live video of each camera in a grid. Detection view shows the boxes around people and the zone outlines. An activity feed lists what just happened. |
| **Alerts** | Every alert with its picture (faces blurred), priority, zone and time. "I'm on it", "Resolve" and "False alarm". Repeats of the same problem are counted on one alert (for example ×5) instead of new messages. Each alert has its own link, used in Telegram. |
| **Reports** | Pick a date range. Alerts per day, by type and by zone, busiest hours, how long each zone was in each state, and camera uptime. Chart or table. Counts only, never people. |
| **Cameras** | Add a camera with a guided wizard that finds cameras on the network, finds the stream and tests the connection first. Switch cameras on or off, edit, remove. Health per camera, with a steady "Reconnecting" or "Weak connection" on a poor network. Tells when something covers part of the view. "Add zone" for a camera. |
| **Zones** | Draw an area on the camera picture, name it, save. Orange dots show where people recently stood, to help draw. Mark an area "Ignored" (people there never count, for example a corridor or a poster). Choose whether a person counts by their feet or any part of the body. |
| **Rules** | Say in a sentence what should happen in a zone: "When people in Store are more than 0 for 1 s, alert with high priority". Seven starting points: Nobody allowed, Must be staffed, Keep clear, No working alone, Too many people, No movement, Safety kit. Time windows (for example night shift only), permit-aware rules, repeat limits per hour. Every change is kept and can be undone. |
| **Permits** | Open a permit to work for a zone for a set time. Rules can stay quiet while a permit is open, or alert only while one is open. |
| **Safety kit** (Preview) | Type the items people must wear (helmet, vest, gloves, shoes, goggles). Test on a camera. A rule alerts when anyone in a zone is missing a ticked item. |
| **Training** | Collect pictures from a camera for a set time, mark them, and measure how accurate detection is on your own site. Unblurred pictures stay on the box, Owner only, deleted after 30 days, and every view is recorded. |
| **People** (Owner and Admin) | Add a person, set their role, choose which features and cameras they get, set a new password, switch them off or on. Nobody can switch themself off, only an Owner can change an Owner, and there is always one Owner. |
| **Change log** (Owner and Admin) | Who did what and when, in plain words, filtered by person, type and dates. Open an entry to see the values before and after. Passwords, tokens and camera addresses are never shown. |
| **Settings** | Every adjustable value in one searchable place (checks per second, alert limits, Telegram and WhatsApp, kit check timing), with the default shown and a reason recorded for each change. |
| **Aivaura** (only us, `/aivaura/`) | Use case library with private prices, which use cases this client has and on how many cameras, which pages they see, features, camera and user limits, end date, Telegram, WhatsApp and Claude details, AI cost. The client cannot see it. |

## 2. Under the hood (true for every screen)

- **Runs on the factory's own computer.** No cloud. Video never leaves the site. Works on the local network, on phone, tablet and desktop.
- **Never identifies people.** No faces, no names, no per-person scores. Only how many people are in a zone. Faces are blurred in stored pictures.
- **Honest when it can't see.** A camera that is off, frozen or lost shows "can't see", never "empty". Alerts never fire on guesses.
- **Changes take effect within seconds**, with no restart. The screen confirms when the cameras are using the new setup.
- **Every change is recorded** (who, what, when) and can be undone.
- **Alerts reach people:** in the app with a sound for high priority, and on Telegram, WhatsApp or both, with a link to the alert. WhatsApp needs the site's own WhatsApp Business account.
- **Sign-in with roles:** Owner, Admin, Supervisor, Viewer.
- **Measures available to rules:** people in a zone, people not moving in a zone, people missing safety kit (Preview).

## 3. Suggested website menu

Top bar: **Product · Use cases · How it works · Privacy · Pricing · Book a demo**

| Menu | Page content |
|---|---|
| **Product** | Overview, then one block per screen from section 1: Today, Live, Alerts, Reports, Rules, Zones, Permits, Safety kit (Preview), Training. One screenshot each. |
| **Use cases** | Restricted areas (chemical store, panel room). Posts that must be staffed (gate, control room). No movement in a work area. Safety kit at the entrance to a shop floor (Preview). Keep clear (fire exits, forklift lanes). No working alone. Too many people in a room. Permits to work. |
| **How it works** | Uses the CCTV cameras you already have. Runs on one PC with a graphics card in your office. Draw zones, write rules in plain sentences, get alerts on Telegram. Setup in a day. |
| **Privacy** | No face recognition, no tracking of individuals, no worker scores. Video stays on site. Blurred pictures. Every change recorded. Built for India's DPDP rules. |
| **Pricing** | Per site or per camera (to be decided by Akshat). |
| **Book a demo** | Contact form. |

Do not claim on the website: fire or smoke detection, person-down detection, vehicle or number plate tracking, a mobile app, email alerts, or that the kit check is certified. None of these are built. WhatsApp alerts are built but not yet tried with a real WhatsApp Business account, so say so until the first site uses them.

## 4. Not built yet (planned, in order)

1. Details open in a side panel everywhere (in progress).
2. (Done: camera moved, covered or blurred.)
3. False alarm rate per rule. (The one-tap "False alarm" mark is done.)
4. Confirm before alerting (several checks agree) and per-camera detection tuning.
5. Try a rule on yesterday before saving it.
6. System health on Today (disk, graphics card, failed sends) and a nightly backup.
7. Escalation to the next person, Telegram offline summary, start on its own after a power cut.
8. Install on a phone's home screen with alerts.
9. Shift summary at the end of each shift.
10. Later, as Preview: person down, smoke and flame, line crossings and flow between areas, site map, gate vehicle register.
