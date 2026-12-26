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
6. **Alerts:** press "I'm on it" or resolve old test alerts, so the list starts clean.
7. Phone (same Wi-Fi): open the address that start.py prints after "Phones on the same network".
8. Telegram: keep the Sampati bot chat open on your phone. New alerts arrive there with a blurred photo
   and a link that opens that exact alert.

## The story

Say: "Your cameras already record everything. Nobody watches them. Sampati watches them for you and
tells the right person the moment something is wrong."

### 1. Live view (2 minutes)
- **Live:** "This is every camera, checked several times a second, on this PC. Nothing goes to the cloud."
- Point at a box around a person: "It finds people. Heads are blurred in saved pictures, unless the Owner switches that off." (Training pictures are never blurred.)
- Tap **Video** and back to **People**: "Normal video, or what Sampati sees."
- On the phone: switch cameras at the top. Live alerts sit under the picture.

### 2. Restricted zone (4 minutes): their first ask
- **Zones:** choose a camera, **Draw a new zone**. Mark the area: click the corners on the picture
  (the toolbar on the picture says how many), then **Finish**.
- Name it "Reactor area". Save. Say: "A zone is just an area. Rules say what should happen there."
- Press **Add a rule for this zone** in the notice. On Rules pick **Nobody allowed**. Save.
- It goes live at once. Wait for "Cameras are using this now". Say: "No restart. And any mistake is
  one click on Undo."
- Someone walks into the area. On **Live** the zone turns red, an alert appears on **Today** within
  seconds, a pop-up appears on every screen, and the alert lands on Telegram. Show the phone:
  "The supervisor gets this wherever they are."

### 3. Not moving (3 minutes): their second ask
- **Rules:** open "No movement on the office floor". Show the sentence and the **Advanced (optional)**
  part: "Don't repeat for 30 min", "How still counts: Normal".
- Say: "For seated desk work we set it to 10 minutes, so it does not ring every time someone types.
  On the plant floor you pick the time that makes sense."
- For a live show: **Add rule**, **No movement**, pick a zone, set **30 s**. Someone stands still there;
  the alert comes after about 35 seconds. Delete the rule afterwards.
- Say: "It counts people who stop moving in a place, for safety. It never names anyone and keeps no
  record per person."

### 4. Safety kit (3 minutes): their third ask, a Preview
- **Safety kit:** "You type what people must wear. Helmet, vest, goggles. No coding."
- **Test on a camera:** pick a camera with a person, tick **Helmet** and **Safety vest**, **Test now**.
  It shows each person with a tick or a cross.
- **Training** (Owner only): "We collect pictures from your own cameras, mark them, and measure how
  good the check is on your plant before it sends alerts."
- Say clearly: "This is a Preview. On your site we test it on your cameras first."

### 5. Not flooding people with alerts (2 minutes)
- **Alerts:** open one. Show the blurred snapshot, **I'm on it**, then **Resolve**, mark **Real** or
  **False alarm**. "Every action is recorded: who, what, when."
- Point at a "×5" badge: "The same problem again counts on the same alert. Telegram is not sent again."
- Say: "Telegram sends at most 10 messages an hour. High priority always goes through. Anything held
  back comes as one summary."
- **Zones:** show an **Ignore** area: "Not your area. People there are never counted."

### 6. Reports and close (1 minute)
- **Reports:** pick "Last 7 days". "Alerts per day, the busiest hours, each camera's uptime."
- "If a camera is unplugged or blocked, Sampati says Can't see. It never pretends a zone is empty."
- Ask: "Which areas would you want watched first?"

## If something goes wrong

| What you see | Do this |
|---|---|
| A tile says "Can't see" | Say: "This is the safety feature: it tells you when it cannot see." Move on. |
| An alert takes long | Rules wait the time you set, plus about 4 s. Keep talking about the rule sentence. |
| "Cameras have not picked this up yet" | Wait 10 seconds and save again. If it stays, restart Sampati (1 minute). |
| Safety kit misses an item | Say: "That is why it is a Preview. We tune it on your cameras." |
| A camera says Can't see but its picture looks fine | Its view changed (lights, or it was touched), so Sampati stops trusting it. Say: "It noticed the camera view changed and stopped trusting it." Restart Sampati after the demo, or before it if needed (1 minute). |
| Page looks stuck | Pull down to refresh (phone) or press F5 (laptop). |
| Nothing works | Close the PowerShell window, start it again (step 2). Takes 1 minute. |

## Do not say
- That it tracks or scores individual workers. It does not, by design.
- That safety kit detection is finished. It is a Preview.
- Any accuracy number we have not measured on their cameras.
- That it can replace a fire alarm or any certified safety system.
