# Demo script: Panila Chemicals

About 15 minutes. Open Sampati on the laptop, and on your phone to show it works there too.

## Morning of the demo (5 minutes)

1. Start Docker Desktop. Wait until it says it is running.
2. In PowerShell, in the Sampati folder:

   ```powershell
   .venv/Scripts/python tools/start.py --lan
   ```

3. Open http://127.0.0.1:8000 and sign in.
4. **Cameras:** every camera has a green dot.
5. **Live:** every tile shows "checked 0 s ago" or "1 s ago".
6. **Incidents:** acknowledge or resolve old test alerts, so the list starts clean.
7. Phone (same Wi-Fi): open the address that start.py prints after "Phones on the same network".
8. Telegram: keep the Sampati bot chat open on your phone. Every new alert arrives there with a blurred photo.

## The story

Say: "Your cameras already record everything. Nobody watches them. Sampati watches them for you and
tells the right person the moment something is wrong."

### 1. Live view (2 minutes)
- **Live:** "This is every camera, checked several times a second, on this PC. Nothing goes to the cloud."
- Point at a box around a person: "It finds people. Faces are blurred in everything it saves."
- Tap **Video** and back to **People**: "Normal video, or what Sampati sees."
- On the phone: tap a camera name at the top, or the arrows, to switch cameras. Live alerts sit under the picture.

### 2. Restricted zone (4 minutes) — their first ask
- **Zones:** choose a camera, **Draw a new zone**, click 4 corners around an area, name it
  "Reactor area", type **Restricted**, **Save to draft**.
- **Rules:** **Add rule**, tap **Restricted area**, pick "Reactor area", **Save to draft**.
- **Publish.** Say: "Nothing changed live until I pressed Publish. And any mistake is one click to undo."
  Wait for "Cameras updated".
- Someone walks into the area. On **Live** the zone turns red, "Someone inside", and an alert appears
  on **Today** within seconds. A pop-up appears on every screen, and the alert with a photo lands on
  Telegram. Show it on your phone: "The supervisor gets this wherever they are."

### 3. Not moving (3 minutes) — their second ask
- **Rules:** **Add rule**, tap **No movement**, pick a zone, set **20 s**, Publish.
- Someone stands still in that zone. After about 25 seconds an alert appears.
- Say: "It counts people who stop moving in a place, for safety. It never names anyone and keeps
  no record per person." (Important for their workers and the law.)

### 4. Safety kit (3 minutes) — their third ask, a Preview
- **Safety kit:** "You type what people must wear. Helmet, vest, goggles. No coding."
- **Test on a camera:** pick a camera with a person, tick **Helmet** and **Safety vest**, **Test now**.
  It shows each person with a tick or a cross.
- Say clearly: "This is a Preview. On your site we test it on your cameras first, then tune it with
  pictures from your plant before it sends alerts."

### 5. Handling the alert (2 minutes)
- **Incidents:** open the alert, show the blurred snapshot, **Acknowledge**, then **Resolve**,
  mark **Real** or **False alarm**. "Every action is recorded: who, what, when."
- **Settings:** "Every number is adjustable here, with an i to explain it."

### 6. Close
- "If a camera is unplugged or blocked, Sampati says Can't see. It never pretends a zone is empty."
- Ask: "Which areas would you want watched first?"

## If something goes wrong

| What you see | Do this |
|---|---|
| A tile says "Can't see" | Say: "This is the safety feature: it tells you when it cannot see." Move on. |
| An alert takes long | Rules wait the time you set, plus about 4 s. Keep talking about the rule sentence. |
| Safety kit misses an item | Say: "That is why it is a Preview. We tune it on your cameras." |
| A camera says Can't see but its picture looks fine | Its view changed (lights, or it was touched), so Sampati stops trusting it. Say: "It noticed the camera view changed and stopped trusting it." Restart Sampati after the demo, or before it if needed (1 minute). |
| Page looks stuck | Pull down to refresh (phone) or press F5 (laptop). |
| Nothing works | Close the PowerShell window, start it again (step 2). Takes 1 minute. |

## Do not say
- That it tracks or scores individual workers. It does not, by design.
- That safety kit detection is finished. It is a Preview.
- Any accuracy number we have not measured on their cameras.
