# Sampati: what an admin can change (settings design)

Version 0.1, 18 December 2026. Implements blueprint 4.1 and 4.2. Every value here is declared once in the settings registry (task P2-03) and appears on the Settings screen without new screen code. Adding a camera or a use case must never need a code change or a restart.

## How settings work

**Levels.** A value can be set at one or more levels. The strongest one set wins: rule > zone > camera > site > product default. The screen always shows the effective value and where it comes from, for example "2 per second, from Site", with "Reset to site value".

**Two kinds of change.**
- **Draft first** (marked D): detection, zones, rules, shifts and anything that changes what counts as an alert. Edited as a draft, tested, published as a new version, can be undone (blueprint 4.4).
- **Immediate** (marked I): look, alert delivery, access and housekeeping. Applied at once, still logged with old and new value.

**Who.** O = Owner, A = Admin. Supervisors and Viewers change nothing here. **Risky** values ask for a reason and show a warning.

**Bulk edit.** Any camera or zone value can be set "for all cameras" or "for selected cameras" in one step. That writes the site level or each camera, the admin chooses.

**Capacity check.** Before publishing a change to cameras, checks per second or model, the screen shows the box's measured capacity against what the setup needs: "This box checks about 25 pictures a second. Your setup needs 31. Lower checks per second on some cameras or use the faster model." Publishing over capacity is blocked unless an Owner overrides with a reason. Capacity comes from the box's own benchmark, run at install and after updates.

**Help icon.** Every value has an "i" icon beside its name. Tapping it opens a short plain-words note from the registry's `help` field: what the value does, what gets better and what gets worse when you raise or lower it, the default, and when to change it. Example for `camera.checks_per_second`: "How many pictures from this camera are checked each second. Higher catches short events sooner but uses more of the box. 2 is enough for headcount. Use 5 for danger zones. If the box is full, the capacity check tells you."

Level letters: S site, C camera, Z zone, R rule.

## 1. Cameras and video

| Key | Plain meaning | Levels | Default | Limits | Who | Kind |
|---|---|---|---|---|---|---|
| `camera.enabled` | Camera is watched. Paused cameras show "Paused", never Empty | C | on | | A | I |
| `camera.source` | Read the camera directly, or through a recorder channel | C | direct | direct, recorder | A | D |
| `camera.detection_stream` | Which stream is checked | S, C | sub | sub, main | A | D |
| `camera.checks_per_second` | How often pictures are checked | S, C | 2 | 0.5 to 10 | A | D |
| `camera.connect_timeout_seconds` | Give up connecting after | S, C | 10 | 2 to 60 | A | I |
| `camera.test_timeout_seconds` | Give up a camera test after | S | 10 | 2 to 60 | A | I |
| `camera.read_timeout_seconds` | Treat as lost when no picture for | S, C | 10 | 2 to 60 | A | I |
| `camera.reconnect_first_wait_seconds` | First wait before reconnecting | S | 2 | 1 to 30 | A | I |
| `camera.reconnect_max_wait_seconds` | Longest wait between tries | S | 60 | 10 to 600 | A | I |
| `live.stream` | Stream used for Live view | S, C | sub | sub, main | A | I |
| `live.pause_off_screen` | Stop feeds not on screen | S | on | | A | I |

The camera itself (name, place, address, login, stream paths, recorder channel, privacy confirmation) is edited in the camera wizard, not here. Logins are stored encrypted and never shown again.

**Effective check rate.** A camera checks at the highest of its own value and what its zones ask for (`zone.min_checks_per_second`). So a danger zone can ask for 5 per second while a headcount zone on the same camera is fine with 2.

## 2. Detection

| Key | Plain meaning | Levels | Default | Limits | Who | Kind |
|---|---|---|---|---|---|---|
| `detect.model` | Person model | S, C | nano | nano, small, medium, large | A | D, risky |
| `detect.runtime` | Hardware used | S | auto | auto, nvidia, intel, cpu | A | D |
| `detect.min_confidence` | How sure the model must be | S, C, Z | 0.40 | 0.10 to 0.95 | A | D |
| `detect.min_person_height` | Ignore people smaller than this share of picture height | S, C | 0.04 | 0.01 to 0.50 | A | D |
| `detect.ignore_areas` | Shapes where people are never counted (posters, mirrors, screens) | C | none | | A | D |
| `detect.batch_cameras` | Check several cameras in one go | S | auto | auto, off | A | I |
| `detection.jpeg_quality` | Picture quality in the Detection view | S, C | 70 | 30 to 95 | A | I |
| `detection.max_width` | Widest Detection view picture in pixels | S, C | 960 | 320 to 1920 | A | I |

## 3. Following people (tracking)

Shown under "Advanced". Used for stay time and line crossings.

| Key | Plain meaning | Levels | Default | Limits | Who | Kind |
|---|---|---|---|---|---|---|
| `track.keep_lost_seconds` | Keep a person's identity when hidden for up to | S, C | 2 | 0.5 to 10 | A | D |
| `track.start_confidence` | How sure to start following someone. Only followed people are counted (D71) | S, C | 0.6 | 0.1 to 0.9 | A | D |
| `track.match_overlap` | How much boxes must overlap between pictures | S, C | 0.1 | 0.05 to 0.9 | A | D |

## 4. Zones and counting

| Key | Plain meaning | Levels | Default | Limits | Who | Kind |
|---|---|---|---|---|---|---|
| `zone.type` | Whether the area is watched or ignored (D47, D51): `watch` (counted), `ignore` (people there are never counted). What should happen in an area lives in rules. Values saved before D51 other than ignore were changed to watch by migration 0020 | Z | watch | watch, ignore | A | D |
| `zone.min_people` | People needed | Z | 1 | 0 to 200 | A | D |
| `zone.max_people` | People allowed (0 for a danger zone) | Z | none | 0 to 200 | A | D |
| `zone.working_hours` | When the zone is watched | Z | every shift | shifts or custom times | A | D |
| `zone.min_checks_per_second` | Faster checking this zone needs | Z | 0 (use camera) | 0 to 10 | A | D |
| `zone.count_by` | How a person counts as inside a zone: `feet` (feet point inside) or `body` (enough of the person box inside, for desks and machines that hide the feet) | S, C, Z | feet | feet, body | A | D |
| `zone.body_overlap` | With `body`: share of the person box that must lie inside the zone | S, C, Z | 0.3 | 0.05 to 1 | A | D |
| `zone.colour`, `zone.name` | Display | Z | | | A | I |
| `zone.feet_dots_kept` | Recent foot dots kept per camera (positions only) | S | 200 | 10 to 2000 | A | I |
| `count.state_hold_seconds` | A zone changes state only after the new state lasts this long; Can't see shows at once. Screens only: alerts about people who are there do not wait for it (D71) | S, C, Z | 4 | 0 to 60 | A | D |
| `count.smoothing_seconds` | Count is the middle value over this time, so one missed picture changes nothing | S, C, Z | 3 | 1 to 30 | A | D |
| `still.window_seconds` | A person counts as not moving after staying in about one spot this long (people not moving in zone). Keep it short: the rule time is added on top | S, C | 4 | 2 to 600 | A | D |
| `still.move_limit` | How far the feet may shift and still count as not moving, as a part of the picture height | S, C | 0.05 | 0.01 to 0.3 | A | D |
| `ppe.check_seconds` | Safety kit check (Preview): how often a camera with a kit rule checks the people in those zones. Never under 15 s on the CPU | S | 5 | 2 to 600 | A | I |
| `ppe.min_score` | Safety kit check: how sure the model must be before an item counts as worn | S | 0.30 | 0.05 to 0.95 | A | I |
| `ppe.max_people_per_check` | Safety kit check: most people checked per camera in one go, largest first | S | 4 | 1 to 20 | A | I |
| `training.keep_days` | Training pictures (unblurred, Owner only) are deleted after this many days (D48) | S | 30 | 1 to 90 | O | I |
| `training.every_seconds` | Starting value for a new collection: how often a camera saves training pictures | S | 30 | 2 to 3600 | O | I |
| `training.max_pictures` | Most pictures one collection keeps; collecting stops there | S | 500 | 10 to 5000 | O | I |
| `training.max_people_per_picture` | Most people cut out of one camera picture, largest first | S | 4 | 1 to 20 | O | I |
| `training.upload_max_mb` | Largest JPEG or PNG you can upload into a collection | S | 10 | 1 to 50 | O | I |
| `count.partly_seen` | When one of two cameras can't see: use the other one, or show Can't see | Z | use other | use other, unknown | A | D |

Zone shapes are drawn on a picture. Shapes are stored as fractions of the picture, so they survive a change of stream or resolution.

## 5. Camera health ("Can't see")

| Key | Plain meaning | Levels | Default | Limits | Who | Kind |
|---|---|---|---|---|---|---|
| `health.no_frame_seconds` | No picture for | S, C | 10 | 3 to 120 | A | D |
| `health.frozen_seconds` | Same picture for | S, C | 30 | 5 to 600 | A | D |
| `health.dark_level`, `health.dark_seconds` | Too dark, for how long | S, C | 18, 15 | 0 to 255, 5 to 600 | A | D |
| `health.blur_ratio`, `health.blur_seconds` | Picture lost its sharpness, for how long | S, C | 0.35, 30 | 0.05 to 0.9, 5 to 600 | A | D |
| `health.moved_level`, `health.moved_seconds` | Camera view changed, for how long (0 is the same view, 1 has nothing in common; light is taken out, D65) | S, C | 0.75, 60 | 0.1 to 0.95, 10 to 1800 | A | D |
| `health.recover_seconds` | Clear for this long before trusted again | S, C | 5 | 1 to 120 | A | D |
| `health.alert_after_seconds` | Send a camera alert after Can't see for | S, C | 60 | 10 to 3600 | A | I |
| `health.blocked_enabled` | Tell me when something blocks a camera (D70) | S, C | on | on, off | A | I |
| `health.blocked_amount` | How much must be blocked: small 22 %, medium 35 %, large 50 % | S, C | medium | small, medium, large | A | I |
| `health.blocked_seconds` | Wait before saying a camera is blocked | S, C | 60 | 20 to 1800 | A | I |
| `health.ai_look_per_day` | AI looks allowed in a day (hidden from the client) | S | 20 | 0 to 500 | A | I |
| `health.ai_look_timeout_seconds` | Wait for the AI look (hidden from the client) | S | 15 | 3 to 60 | A | I |
| `health.rupees_per_dollar` | Only for showing the AI cost in rupees (hidden from the client) | S | 92.5 | 1 to 1000 | A | I |
| `camera.reconnect_grace_seconds` | A drop reads "Reconnecting" for (D67) | S | 60 | 10 to 600 | A | I |
| `camera.weak_drops`, `camera.weak_minutes` | This many drops in this many minutes read "Weak connection" | S | 3, 30 | 2 to 50, 5 to 240 | A | I |

`health.learn_view_from` is set by the "This is the new normal view" button on Cameras and is not listed on the screen.
A client sees only the settings in `backend/app/modules/settings/client.py`. Aivaura sees all of them.

Vision (P3-03) reads every `health.*` value above, `camera.connect_timeout_seconds`, `camera.read_timeout_seconds` and the two `camera.reconnect_*` waits when it starts, with camera values winning over site values. The "i" help text for each is in `backend/app/modules/settings/lang/en.json`. A live camera that sends nothing turns its zones Unknown within 15 s (3 s smoothing window, 10 s no-picture limit, 1 s checks), and the reconnect waits double from the first wait up to the longest.

Action, not a setting: "Accept new view" after a camera was moved on purpose. Logged.

## 6. Rules

Each rule is a sentence (blueprint 4.3) with its own fields: measure, zones, compare, value, time, schedule, severity, cooldown, who to tell, how, escalation. Registry holds only the defaults for new rules:

| Key | Plain meaning | Levels | Default | Limits | Who | Kind |
|---|---|---|---|---|---|---|
| `rule.default_for_seconds` | Default "for how long" | S | 180 | 0 to 86400 | A | D |
| `rules.cooldown_minutes` | Don't repeat: after a rule alerts, the same problem in the same place inside this time is counted as a repeat on that alert, not a new one. A rule can set its own (D45) | S, R | 30 | 0 to 1440 | A | I |
| `rule.publish_requires_test` | Publish only after a test run | S | on | | O | D, risky |
| `permits.max_hours` | Longest a permit to work on a zone can be opened for; it closes by itself at its end time (D43) | S | 8 | 1 to 72 | A | I |
| `rules.clear_after_seconds` | Clear only after: an alert ends (and closes by itself) only when the zone has been fine for this long, so a short flicker does not start a new one. A rule can set its own (D45) | S, R | 60 | 0 to 3600 | A | I |

## 7. Shifts and time

| Key | Plain meaning | Levels | Default | Limits | Who | Kind |
|---|---|---|---|---|---|---|
| `site.timezone` | Time zone shown | S | Asia/Kolkata | IANA zones | O | I, risky |
| `site.week_off_days` | Weekly off | S | Sunday | days | A | D |

Shifts, breaks and holidays are edited on People and shifts. A shift crossing midnight belongs to the day it started (fixed).

## 8. Alerts

| Key | Plain meaning | Levels | Default | Limits | Who | Kind |
|---|---|---|---|---|---|---|
| `alert.channels_enabled` | Screen, sound, Telegram, WhatsApp, email; later SMS, call | S | screen, sound | | A | I |
| `alert.whatsapp_enabled` | Send every new incident to WhatsApp. Refused until the `SAMPATI_WHATSAPP_*` lines are filled in (D63) | S | off | | A | I |
| `alert.telegram_enabled` | Send every new incident to Telegram; Cleared messages only with `alert.telegram_send_cleared` (D39) | S | on | | A | I |
| `alert.telegram_poll_seconds` | How often new incidents are looked for | S | 5 | 2 to 60 | A | I |
| `alert.telegram_max_age_minutes` | Older incidents are never sent; failed sends are given up at this age | S | 30 | 1 to 1440 | A | I |
| `alert.telegram_timeout_seconds` | Wait for Telegram or WhatsApp to answer. This and the `alert.telegram_*` lines below and above, except `_enabled`, hold for both apps (D63) | S | 10 | 2 to 60 | A | I |
| `alert.telegram_retry_wait_seconds` | First wait after a failed send, doubles each time | S | 10 | 2 to 600 | A | I |
| `alert.telegram_send_cleared` | Also send a short Cleared message when an alert ends. Off: only new alerts are sent | S | off | | A | I |
| `alert.telegram_max_per_hour` | Most alert messages in any hour, counted for Telegram and for each WhatsApp number by itself; the rest are held back and named in one summary. The app still shows all (D45) | S | 10 | 1 to 200 | A | I |
| `alert.telegram_high_always` | High priority alerts are sent even over the hourly limit | S | on | | A | I |
| `alert.telegram_summary_minutes` | How often one summary of held back alerts is sent, only when something was held | S | 60 | 15 to 1440 | A | I |
| `alert.telegram_photo_wait_seconds` | Wait for the blurred picture before sending without it | S | 5 | 0 to 60 | A | I |
| `alert.sound` | Sound on screen alerts | S | on | | A | I |
| `alert.quiet_hours` | No messages in these hours (high severity still goes) | S, per person | none | | A | I |
| `alert.max_per_person_hour` | Above this, group the rest into one message (per person, later; each app has `alert.telegram_max_per_hour`) | S | 10 | 1 to 100 | A | I |
| `alert.retry_count`, `alert.retry_wait_seconds` | Tries before a message counts as failed | S | 5, 30 | 0 to 20, 5 to 600 | A | I |
| `alert.offline_summary_after_minutes` | After an outage, older alerts go as one summary | S | 30 | 5 to 240 | A | I |
| `alert.message_templates` | Message text per language | S | built in | | A | I |
| `alert.camera_alerts_to` | Who hears about cameras that can't see | S | Admin group | alert groups | A | I |

Alert groups (who gets told: names, phone numbers, opt-in) are edited on People and shifts.

## 9. Incidents

| Key | Plain meaning | Levels | Default | Who | Kind |
|---|---|---|---|---|---|
| `incident.severity_names` | Names for low, medium, high | S | Low, Medium, High | A | I |
| `incident.close_reasons` | Reasons offered when closing | S | built-in list | A | I |
| `incident.note_required_for` | Marks that need a note | S | False alert | A | I |
| `incident.strip_frames` | Blurred pictures kept per alert, spread over the rule's waiting time, start to alert, 3 to 5 (A-11) | S | 4 | A | I |
| `incident.strip_max_width` | Widest each alert picture is kept and saved, in pixels, 320 to 1280 (A-11) | S | 640 | A | I |

## 10. Catch-up after outages (blueprint 3.5)

| Key | Plain meaning | Levels | Default | Limits | Who | Kind |
|---|---|---|---|---|---|---|
| `buffer.enabled` | Keep a local copy of video | S, C | on | | A | I |
| `buffer.keep_hours` | Hours of local video kept | S | 24 | 1 to 168 | A | I |
| `buffer.min_free_disk_gb` | Delete oldest video before free space drops below | S | 20 | 5 to 500 | A | I |
| `recovery.enabled` | Check the time Sampati was off | S | on | | A | I |
| `recovery.min_gap_seconds` | Gaps shorter than this are ignored | S | 30 | 5 to 600 | A | I |
| `recovery.max_catchup_hours` | Look back at most. 72 covers a weekend | S | 72 | 0 to 168 | A | I |
| `recovery.load_percent` | How hard to work on old video. 50 rests as long as it works | S | 50 | 10 to 100 | A | I |
| `recovery.margin_seconds` | Look closely this long before and after a person is seen | S | 30 | 5 to 120 | A | I |
| `clock.max_offset_seconds` | Warn when a camera or recorder clock is off by more | S | 60 | 5 to 3600 | A | I |

The buffer is always looked at first, then the recorder. The recorder address and its view-only login are `SAMPATI_RECORDER_HOST`, `SAMPATI_RECORDER_USER` and `SAMPATI_RECORDER_PASSWORD` in `local/dev.env` (never `.env`); each camera's channel is found by its address (D53). Progress is saved with the results, not on a timer.

## 11. Privacy

| Key | Plain meaning | Levels | Default | Limits | Who | Kind |
|---|---|---|---|---|---|---|
| `privacy.head_blur` | Blur heads in snapshots, clips and alerts | S, C | on | | O | I, risky |
| `privacy.unblur_roles` | Who may see unblurred images (always logged) | S | Owner | roles | O | I, risky |
| `privacy.snapshot_keep_days` | Keep snapshots | S | 30 | 1 to 365 | O | I |
| `privacy.clip_keep_days` | Keep incident clips | S | 30 | 1 to 365 | O | I |
| `privacy.clip_before_seconds`, `privacy.clip_after_seconds` | Clip length around an incident | S | 10, 20 | 0 to 120 | A | I |
| `privacy.detection_view_roles` | Who may open Detection view | S | Owner, Admin | roles | O | I |

## 12. Access

| Key | Plain meaning | Levels | Default | Limits | Who | Kind |
|---|---|---|---|---|---|---|
| `access.session_minutes` | Signed out after inactivity | S | 30 | 5 to 480 | O | I |
| `access.refresh_days` | Stay signed in on a device for | S | 7 | 1 to 30 | O | I |
| `access.token_minutes` | Login token lasts (the screen renews it quietly) | S | 15 | 5 to 60 | O | I |
| `access.lockout_attempts`, `access.lockout_minutes` | Lock after wrong passwords | S | 5, 15 | 3 to 10, 5 to 1440 | O | I |
| `access.support_enabled`, `access.support_hours` | Sampati support access, and how long | S | off, 4 | 1 to 72 | O | I, risky |

Roles and what each may see and do are edited on the roles grid.

## 13. Look, reports, system

| Key | Plain meaning | Levels | Default | Who | Kind |
|---|---|---|---|---|---|
| `look.logo`, `look.accent_colour` | Client branding (colour checked for contrast) | S | Sampati | A | I |
| `look.language` | Language of screens and alert messages (English, Hindi, Gujarati, Marathi, Bengali, Tamil, Telugu, Kannada, Malayalam, Punjabi, Odia and Assamese) | S | English | A | I |
| `look.date_format`, `look.time_format` | Date and time display | S, per person | DD MMM YYYY, 24 h | A | I |
| `look.theme` | Light or dark (control room) | S, per person | light | A | I |
| `report.sections`, `report.schedule`, `report.recipients` | Scheduled report | S | daily, off | A | I |
| `system.log_keep_days` | Keep system logs | S | 90 | O | I |
| `system.backup_time`, `system.backup_keep`, `system.backup_target` | Nightly backup | S | 02:00, 14, local disk | O | I |
| `vision.config_poll_seconds` | How fast a published change reaches the cameras | S | 5 | A | I |
| `versions.camera_wait_seconds` | Wait after a save before warning that the cameras have not picked it up (10 to 300 seconds) | S | 30 | A | I |
| `reports.max_days` | Longest period one report on the Reports screen covers (1 to 366 days) | S | 92 | A | I |
| `vision.zone_sample_seconds` | How often counts are stored | S | 10 | A | D |

## 14. Fixed in code, never adjustable

The five rules in blueprint 1.2, the audit log, password rules, the legal limits in blueprint 9, a person counted by the bottom centre of their box, a point on a zone line counting as inside, two cameras never adding, Unknown never shown as 0, and the minimums behind every limit above (for example a session can never last longer than 8 hours).

## 15. Open choices for Akshat
1. Default checks per second: decided, 2 for headcount zones, 5 for danger zones (D23).
2. Should Supervisors be allowed to change quiet hours for themselves?
3. Default snapshot and clip retention of 30 days, until a lawyer advises (blueprint 9).
