# Plan: blocked camera, provider control, client access

Internal, for Aivaura only. Written 28 December 2026. Nothing here is built until a step in section 8 is ticked.

## 1. Who controls what

| Level | Who | Can do | Cannot do |
|---|---|---|---|
| 1. Provider | Aivaura only | Choose which features the site has, camera and user limits, API keys, message accounts, technical settings | |
| 2. Client admin | The client's owner or manager | Add people, choose what each one sees, alert rules, quiet hours, language | See or switch on a feature that Aivaura has not given |
| 3. Client user | Supervisor, guard, viewer | Use only the features and cameras the client admin gave | Open Settings |

One rule decides everything: **a person sees a feature only if Aivaura gave it to the site AND the client admin gave it to that person.**

Today the top role is Owner, and it sees every setting. The client must not get Owner as it is now. A new Provider role goes above it.

## 2. The provider page

- Its own address, not in any menu. Only the Provider login opens it.
- For everyone else the address and its API answer "not found", not "not allowed", so it gives no hint.
- Password plus a 6 digit code from an authenticator app. Signs out after 15 minutes idle. Locks after 5 wrong tries. One recovery code, kept offline.
- A different password for every client. If one leaks, the others are safe.
- API keys and message tokens are stored encrypted. The page shows only the last 4 characters, never the whole key.
- Every change made there is logged.

**What encryption can and cannot do.** Sampati runs on the client's PC. A person with Windows admin rights and enough skill can reach any file on it, so hiding a page is not enough. The strong answer is a **signed feature file**: Aivaura signs the list of features with a private key that never leaves Aivaura. The app only checks the signature. If someone edits the database or the file, the signature fails and the app keeps the last valid list. Losing the file must never stop safety alerts.

**Tell the client.** The agreement should say that Aivaura keeps a service login for support, and that its use is logged. The page can stay out of sight, but the login should not be a secret. A client who finds a hidden login on their cameras will not trust us again.

## 3. Feature switches

| Feature | New client gets | Reason |
|---|---|---|
| Today, Live, Alerts | On, always | The core product |
| Reports | On | Shows value every week |
| Cameras: see names and status | On | |
| Cameras: add, edit, address and login | Provider only | Technical, and holds passwords |
| Zones, Rules | View on, edit off | Wrong edits cause false alerts. Turn on when trained |
| Permits | By plan | |
| Safety kit | By plan | |
| Blocked camera alert | On | Protects every other feature |
| AI second look (section 5) | Off | Costs money per picture |
| Telegram, WhatsApp | By plan | The client gets the on and off switch, never the account details |
| Users | Client admin only | |
| Changes log | Client admin only | |
| Training | Provider only | Unblurred pictures, technical |
| Detection view (boxes) | Provider only | For tuning |

- Off means gone: no menu item, no page, no API answer, no alert, no mention in reports.
- Turning a feature off keeps its data. Turning it on again brings the data back.
- Limits per site: number of cameras, number of users, end date with 15 days' warning. After the end date, alerts continue and only extras lock.
- Ready-made plans (Basic, Safety, Full), then change single switches for one client.

## 4. Users inside a client

- The client admin adds people, picks a role, then can change single features for that person.
- **Cameras per person** matter as much as features. A canteen supervisor should not see the accounts office. The limit must apply to live video, alerts, pictures, reports and messages alike.
- Alerts per person: which cameras, which priority, which hours.
- The last active client admin cannot be removed.
- Removing a person signs them out everywhere at once.
- One login per person. A shared login makes the log useless.

## 5. Blocked camera

### What exists
The app checks for: no picture, frozen, dark, blurred, moved. There is no "blocked". Tested on two Office floor clips with blockers drawn on the picture, one picture a second:

| Covered | Today's checks | New method: share of the view that is lost |
|---|---|---|
| Nothing, 100 minutes later | Quiet, correct | 22 to 29 % (light change only) |
| 15 % | Missed | 28 to 35 %, too close to normal |
| 25 % | Caught, but called "frozen" | 34 to 45 % |
| 40 % | Caught, but called "frozen" | 41 to 56 % |
| 60 % | Caught, but called "frozen" | 51 to 73 % |
| 100 % | Caught, but called "frozen" | 67 to 100 % |

**Feasible:** yes, from about a quarter of the view upwards, on the existing PC, about 16 ms per check. Below that, one check cannot tell a blocker from evening light. These were drawn blockers on one camera. Real ones (cloth, carton, truck, spider web, spray, hand) must be tried on all five cameras before we quote any figure.

### How it will decide
1. **Learn each camera's normal view**, by itself, for day and night separately. Published tests show that one fixed limit does not carry over from one camera to another.
2. **Split the view into small tiles** and find which have lost their usual detail.
3. **Ask if it is only a person or vehicle.** The person model already runs, so a person standing close is not a blocker.
4. **Wait.** Default 60 seconds, so a passing truck or an open door stays quiet.
5. **Say what matters:** "Entrance: 60 % of the view is blocked since 10:42. Gate zone can't be watched." With the picture now and the normal picture.
6. **Zones that are covered become "Can't see". Zones that are still clear keep working.** Today one problem turns off the whole camera.
7. **AI second look, only if switched on:** one question to the AI, only when step 4 is reached, to name the object and drop false alarms.
8. **Clear by itself** when the view is back. A button "This is the new normal view" for furniture that has moved.

Settings for the client admin: on or off, how much must be blocked (small, medium, large), wait time, who is told. Everything else is on the provider page.

### Without a key and with a key
| | On this PC (default) | With AI second look |
|---|---|---|
| Finds a blocked view | Yes | Yes |
| Says what is blocking | No | Yes |
| Internet | Not needed | Needed. If it fails, the alert still goes out |
| Pictures leave the site | No | Yes, one with heads blurred. The client must agree in writing |
| Cost | Rs 0 | See section 6 |

## 6. Cost

Official Claude prices, 28 December 2026, Rs 92.5 to a dollar. One look sends two pictures (normal and now, 1280 x 720, about 2,400 tokens), about 500 tokens of text, and gets about 150 back. These are estimates, before GST, with no thinking tokens.

| Model | One look | 10 cameras, 5 looks a day each, a month | 10 cameras, a look every minute, a month |
|---|---|---|---|
| Haiku 5.5 | Rs 0.03 | about Rs 50 | about Rs 14,600 |
| Sonnet 5.6 | Rs 0.68 | about Rs 1,000 | about Rs 2.9 lakh |
| Opus 5.6 | Rs 1.35 | about Rs 2,000 | about Rs 5.8 lakh |

- **Choice:** the PC does the watching and Haiku is asked only when something looks wrong. Never send every minute to an AI.
- A daily limit per site, set by us. When it is reached, the local check carries on alone.
- The provider page shows looks used and rupees spent this month, per client.
- One key per client, so the bill is clear and one key can be stopped.
- WhatsApp messages are billed by Meta separately. Check Meta's India rate before quoting.

## 7. Technical details the client can see today

| Found | Fix |
|---|---|
| Settings, Alerts lists the names of setup lines and a file on the PC | Client sees "Not active. Contact Aivaura". Details move to the provider page |
| Two server messages name the same file | Same wording |
| 88 settings, most open to an Admin, with words like stream, model and confidence | Client keeps about 15 plain ones. The rest are provider only |
| Camera form shows port, stream and path | Provider only |
| A page listing all 66 API addresses opens without sign-in, also on the office network | Close it outside development |
| Cameras, Zones, Rules and Settings show in the menu for every role | Menu follows the feature switches |

A test will read all client screen text in all twelve languages and fail if a technical word comes back.

## 8. Order of work

Each step ends working and tested, with docs and all twelve languages.

- [x] 1. Hide technical details and close the API list. Small, and needed before any client sees the app
- [x] 2. Steady camera status (section 9)
- [x] 3. Provider role, login with a 6 digit code, provider page
- [x] 4. Feature switches, checked in the API first, then the menu and pages
- [x] 5. Client admin settings, features and cameras per person
- [~] 6. Blocked camera on the PC: built and tested. Still to do: try real blockers on all five cameras
- [x] 7. AI second look with key, limit and cost display
- [x] 8. Signed feature file, and try to break in as a client

**Things that can go wrong**
- Hiding a button but leaving the API open. Every switch is tested by calling the API directly as each role.
- Live video, pictures and message links going around the camera limit.
- We lose the provider password: recovery code, plus a reset that needs our signing key.
- A client's old users after the upgrade: each gets the access they have now, and nothing more.
- Alerts already waiting when a feature is turned off are dropped, not sent late.

## 9. Why cameras flip between Healthy and Can't see

Checked on the running app on 28 December, about 16:50.

- All five cameras lose the picture for 10 to 30 seconds and come back, at nearly the same time. The only reason recorded is "no picture arriving". Between 16:40 and 16:50 it happened 35 times.
- **This PC reaches the cameras over a USB Wi-Fi adapter.** The router answers in 112 ms on average and 267 ms at worst. A cable normally gives 1 to 2 ms. Two cameras lost some of the test messages. The network cable port on the PC is unplugged.
- Our own tests also ran between 16:40 and 16:50 and loaded the PC, which made it worse. But the drops went on after they stopped, and the same pattern was there on 23, 24, 25 and 26 December.
- So "Can't see" is true at that moment. The screen is wrong to jump with each short drop.

**Fix**
1. Connect the PC to the router or camera switch with a network cable. Do this first. No code can replace it.
2. App: after a short drop show "Reconnecting" and hold it steady. Show "Can't see" only after the drop lasts. Never show "Empty" meanwhile.
3. App: if a camera drops again and again, show one steady "Weak connection" with how often it dropped, and send one message, not many.
4. App: if all cameras drop together, say "Network problem at this site", not five camera problems.

## 10. Is any AI used today

- (Written before step 7. Since then the AI second look is the one exception: off until we give the feature and a key, D70.)
- **No outside AI and no API key.** The code has no call to Claude, OpenAI, Gemini or any other AI service.
- Finding people and checking safety kit runs on models inside this PC. No charge per picture, and video is not sent out.
- What does go out: Telegram alerts with the picture, and WhatsApp when it is set up.
- Rule from now on: an outside AI is used only for a feature that is switched on, with a key, and with a daily limit.

## Sources

- Claude prices: https://platform.claude.com/docs/en/about-claude/pricing
- Picture tokens: https://platform.claude.com/docs/en/build-with-claude/vision
- Fixed limits do not carry over between cameras: https://arxiv.org/pdf/2607.14760
- Axis blocked image check, 60 second wait: https://help.axis.com/axis-image-health-analytics
- Rupee rate, 22 December 2026: https://bestexchangerates.com/rates/usd-to-inr
