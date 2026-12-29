# Using Sampati at a new place

For a first-time user on a network Sampati has never seen. Decisions behind it: D54.

## Before you go
- Ask for the camera username and password, and a view-only login for the recorder with remote playback allowed.
- On another PC: copy the project with the `models` folder and `local/bin/go2rtc.exe`. They are not in git. Never copy `local/dev.env`; a new one is made.
- Install Docker Desktop, Python 3.12, Node 24 and pnpm 9, then follow "Start everything" in the README.

## Setup
1. Connect the PC to the same network as the cameras. Office Wi-Fi is often a separate network from the cameras.
2. Start with `.venv/Scripts/python tools/start.py --no-demo`. The first time it asks you to make your login.
3. Open Cameras, Add a camera, then "Find cameras on this network". Pick one, type its name and login, leave the stream paths empty, and test. You must see the right picture before you save.
4. Draw a zone, add a rule, publish, then stand in the zone and check the alert.
5. For missed time: put the recorder's address and login in `local/dev.env` (`SAMPATI_RECORDER_HOST`, `_USER`, `_PASSWORD`), run `.venv/Scripts/python -m tools.recorder_speed`, then restart Sampati.
6. Make your own page and choose the client's features: `docs/START_HERE.md` section 9.

On the same PC as before: delete or switch off the old place's cameras, and change or empty the three recorder lines.

## When something fails

| What you see | What to check |
|---|---|
| No cameras answered | The PC is on another network, or a firewall blocks the search. Type the address by hand |
| Not on the same network | The address is a private one that this PC cannot be next to. Join the camera network |
| Refused the username or password | Stop after one or two tries, cameras lock. Some makes (Tapo) need a separate camera account made in their app |
| Answered, but not on that stream path | Ask the installer for the RTSP path. Some makes need RTSP switched on first |
| Live video does not play, the test picture does | The stream is H.265. Ask the installer to set the sub stream to H.264 |

## What works where
- Tried on real devices: Prama cameras and a Prama recorder (Hikvision family) only.
- Built from the makers' or public guides, not tried on real devices: TP-Link, Uniview, Dahua, Reolink, and any camera that tells its paths over ONVIF.
- Missed time from the recorder works with the Hikvision family only. With another make, live watching works and the missed time stays "Can't see".
- A recorder with several cameras: the search finds the recorder once. Add each camera with its own path, for example `/Streaming/Channels/202` for the second one.
- Battery cameras and cameras that work only through a phone app cannot be used.
