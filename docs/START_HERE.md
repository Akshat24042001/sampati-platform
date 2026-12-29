# Sampati, from the start

No commands to remember. Double-click **Start Sampati.bat** in the Sampati folder.

## 1. Once on a new PC (already done on the office PC)
1. Install Python 3.12, Docker Desktop, Node 24 and pnpm 9.
2. Copy the Sampati folder. Also copy the `models` folder and `local/bin/go2rtc.exe` from a PC where
   Sampati works. Do not copy `local/dev.env`, a new one is made.
3. Double-click **Start Sampati.bat**. The first time it installs what it needs, which takes a while.

For a desktop icon: right-click **Start Sampati.bat**, Send to, Desktop (create shortcut).

## 2. Every day
1. Double-click **Start Sampati.bat**.
2. Type `1` and press Enter. (`2` also lets phones on the same Wi-Fi open it. Windows may ask to allow it.)
3. Wait. It starts Docker Desktop if needed, then the database, then Sampati. Your browser opens by itself.
4. Sign in. On the very first run the black window first asks you to choose a username and password.
   The password does not show while you type.
5. Keep the black window open. Closing it stops Sampati, unless you turned on section 2b.

## 2b. Let Sampati start by itself (for a PC that must always watch)
1. Double-click **Start Sampati.bat**, type `5`, and answer whether phones may open it. Type `5` again to turn it off.
2. From then on Sampati starts when someone signs in to Windows, without a window. If all of it stops, it is
   started again within about 5 minutes. If one part stops, only that part is started again, in seconds.
3. What it writes goes to `local\logs\sampati.log`.

For a PC nobody visits, three more things are needed. Sampati cannot do them for you:
- **Power back on:** in the PC's BIOS, set "Restore on AC power loss" (the name differs by make) to On.
- **Sign in by itself:** Docker Desktop needs a signed-in Windows user. Until someone signs in, nothing runs.
  Windows can sign in by itself, but then anyone at the PC gets in. Do it only if the PC is in a locked room.
- **No sleep:** in Windows power settings, set Sleep to Never.

## 3. To stop
1. Double-click the file again and type `6`. Or click the black window and press **Ctrl + C** (if Windows asks
   "Terminate batch job?", type `Y`). It stays stopped until you start it, or sign in to Windows again.
2. To free memory too: double-click the file again, type `4`, then close Docker Desktop.

## 4. First setup inside Sampati
Skip what is already set up.
1. **Cameras**: Add a camera, then "Find cameras on this network". Pick one, type its name, username and
   password, leave the stream paths empty, test, check the picture, save.
2. **Zones**: choose a camera, "Draw a new zone", click the corners, finish, name it, save.
3. **Rules**: "Add a rule for this zone", choose what should happen there, save. It goes live at once.
4. **Test**: walk into the zone and check that an alert appears.
5. **People**: add the people who should sign in and choose their role.

On the Rules screen each rule shows what it is doing (watching now, alert open, paused, can't see, off).
The switch turns a rule off without deleting it.
In **Settings**, tab **Alerts**, turn on **Camera alert** to be told when a camera stops.
Rules can also watch for a person near a vehicle, a vehicle waiting and stray animals (new, not yet proven on site). On cameras that watch vehicles, set **Person model** to Small in Settings, tab **Counting and zones**.

## 5. Alerts on your phone
Settings, tab **Alerts**, has one switch each for Telegram and WhatsApp. Use one, both or none.
An app stays locked until its lines in `local/dev.env` are filled in. **Send a test** checks it.

### Telegram (already set up on the office PC)
1. In Telegram, message `@BotFather`, send `/newbot`, follow the steps and copy the token.
2. Send any message to your new bot.
3. Open `https://api.telegram.org/bot<token>/getUpdates` in a browser and copy the number after `"chat":{"id":`.
4. Put both in `local/dev.env` as `SAMPATI_TELEGRAM_BOT_TOKEN=` and `SAMPATI_TELEGRAM_CHAT_ID=`.
5. Stop Sampati and start it again. Never share the token or this file.

### WhatsApp (needs a WhatsApp Business account with Meta)
1. In [Meta for Developers](https://developers.facebook.com/apps) make a Business app, add WhatsApp, and add the phone number that will send the alerts.
2. In WhatsApp Manager, make a message template. Name `sampati_alert`, category **Utility**, language **English**, header **Image**, and this body:
   ```
   Sampati camera alert
   {{1}}
   {{2}}
   You get this message because alerts are switched on for your site in Sampati.
   ```
   Meta asks for examples. For `{{1}}` use `HIGH Someone entered Store`, for `{{2}}` use `1 person seen, none allowed | 10:42`. Wait until it says approved.
3. In Meta Business settings, make a **System user** and a token for it that does not expire, with the permission `whatsapp_business_messaging`. The token on the "Getting started" page stops after a day.
4. In `local/dev.env` fill in three lines:
   - `SAMPATI_WHATSAPP_TOKEN=` the token
   - `SAMPATI_WHATSAPP_PHONE_NUMBER_ID=` the **Phone number ID** Meta shows, not the phone number
   - `SAMPATI_WHATSAPP_TO=` who gets alerts, with + and country code, for example `+919812345678,+919812345679`
5. Stop Sampati and start it again. Settings, tab **Alerts**: turn on WhatsApp and press **Send a test**.

Good to know: Meta charges for each message, and Meta decides whether it counts as Utility or Marketing. Ask people before adding their number. If you gave the template another name or language, also add `SAMPATI_WHATSAPP_TEMPLATE=` and `SAMPATI_WHATSAPP_TEMPLATE_LANGUAGE=`.

## 6. Missed time (PC was off)
The recorder's address and login go in `local/dev.env` (`SAMPATI_RECORDER_HOST`, `_USER`, `_PASSWORD`).
When Sampati starts again it checks the recorded video for the time it was off and sends what it finds,
marked as found later. It can take hours. It works with Hikvision family recorders like the Prama one.

## 7. Screens
| Screen | What you do there |
|---|---|
| Today | See what needs attention now |
| Live | Watch all cameras |
| Alerts | Open an alert, press "I'm on it", resolve it. "False alarm" marks a wrong one; press Resolve as well to close it |
| Reports | See alerts over a date range |
| Settings | Change how Sampati behaves. Each tab is one group; search looks through all of them |

## 8. If something goes wrong
| What you see | What to do |
|---|---|
| Docker did not get ready | Open Docker Desktop, read its message, restart the PC if stuck |
| A camera says "View blocked" | Remove what covers it. If things were moved on purpose, press "This is the new normal view" on Cameras |
| Cameras say "Weak connection" | Connect the PC with a network cable, not Wi-Fi |
| Cameras show no picture | PC must be on the same network as the cameras. Check camera power and Wi-Fi |
| Forgot your password | Start the file, type `3`, make a new Owner login |
| No Telegram messages | Check internet and the two Telegram lines in `local/dev.env` |
| No WhatsApp messages | Settings, tab Alerts, **Send a test**: it shows Meta's reason. If the test is accepted but nothing arrives, check the number and WhatsApp Manager, as Meta reports failed delivery only there |
| Black window shows an error | Take a photo or copy the text and share it. Do not share `local/dev.env` |

## 9. Your own page (only for Aivaura)
Here you choose which features a client gets. The client never sees it. Do this once for each client, at the PC, after Sampati has started:

1. Open PowerShell in the Sampati folder and run `.venv/Scripts/python -m backend.app.modules.provider.cli create --username aivaura`.
2. Type a password of at least 14 characters, a different one for every client. It is not shown while you type.
3. In an authenticator app on your phone, add the key it shows. Keep the recovery code on paper or in a password manager, not on this PC.
4. Open Sampati's address followed by `/aivaura/` and sign in with the password and the 6 digit code.

- On a PC that already has cameras, every feature stays on until you change it. On a new PC the client starts with the basics only, until you choose a plan.
- **Use cases for this client:** tick what they bought, one by one or a whole pack, and type on how many cameras. Empty means all. The client can then only make rules from these. On a PC that was already in use, press **Start with use cases** first.
- **Pages the client sees:** tap a page to hide it.
- **Use case library:** press **Add use case** to make a new one, no developer needed. Type your price there; the client never sees it. What a use case watches for cannot be changed later, so make a copy for that.
- Each time you save features or ticks it asks for your password.
- Telegram, WhatsApp and the Claude key can be typed there. Then the lines in `local/dev.env` are not needed.
- Lost the phone or password: run the same command with `reset` in place of `create --username aivaura`, and type the recovery code.
- Give the client an Owner or Admin login. In **People** they add their own staff and choose what each one sees.

## Good to know
- Sampati watches only while the PC is on, someone is signed in to Windows, and it was started (by you or by section 2b).
- Keep at least 20 GB free on D:. Below that, Sampati deletes its oldest saved video.
- For a place with different cameras, see `NEW_SITE.md`.
