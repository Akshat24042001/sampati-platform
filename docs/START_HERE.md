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
In **Settings**, turn on **Camera alert** to be told when a camera stops.
Rules can also watch for a person near a vehicle, a vehicle waiting and stray animals (new, not yet proven on site). On cameras that watch vehicles, set **Person model** to Small in Settings.

## 5. Telegram alerts (already set up on the office PC)
1. In Telegram, message `@BotFather`, send `/newbot`, follow the steps and copy the token.
2. Send any message to your new bot.
3. Open `https://api.telegram.org/bot<token>/getUpdates` in a browser and copy the number after `"chat":{"id":`.
4. Put both in `local/dev.env` as `SAMPATI_TELEGRAM_BOT_TOKEN=` and `SAMPATI_TELEGRAM_CHAT_ID=`.
5. Stop Sampati and start it again. Never share the token or this file.

## 6. Missed time (PC was off)
The recorder's address and login go in `local/dev.env` (`SAMPATI_RECORDER_HOST`, `_USER`, `_PASSWORD`).
When Sampati starts again it checks the recorded video for the time it was off and sends what it finds,
marked as found later. It can take hours. It works with Hikvision family recorders like the Prama one.

## 7. Screens
| Screen | What you do there |
|---|---|
| Today | See what needs attention now |
| Live | Watch all cameras |
| Alerts | Open an alert, press "I'm on it", resolve it |
| Reports | See alerts over a date range |
| Settings | Change how Sampati behaves |

## 8. If something goes wrong
| What you see | What to do |
|---|---|
| Docker did not get ready | Open Docker Desktop, read its message, restart the PC if stuck |
| Cameras show no picture | PC must be on the same network as the cameras. Check camera power and Wi-Fi |
| Forgot your password | Start the file, type `3`, make a new Owner login |
| No Telegram messages | Check internet and the two Telegram lines in `local/dev.env` |
| Black window shows an error | Take a photo or copy the text and share it. Do not share `local/dev.env` |

## Good to know
- Sampati watches only while the PC is on, someone is signed in to Windows, and it was started (by you or by section 2b).
- Keep at least 20 GB free on D:. Below that, Sampati deletes its oldest saved video.
- For a place with different cameras, see `NEW_SITE.md`.
