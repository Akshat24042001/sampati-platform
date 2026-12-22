# Open Sampati from outside the office (VPN)

Sampati stays on the office PC. Nothing is opened to the internet and no port is forwarded on the router.
A private VPN called Tailscale links your phone and the office PC, as if both were on the office Wi-Fi.

## What you need

- A Tailscale account. The free Personal plan is for non-commercial use only, so for a client site use a
  paid plan. Check the current plans at https://tailscale.com/pricing before you sign up.
- About 15 minutes.

## Steps

1. **On the office PC:** download Tailscale for Windows from https://tailscale.com/download and install it.
   Sign in. The PC appears in your Tailscale admin page with a name, for example `office-pc`.
2. **On your phone:** install the Tailscale app (Play Store or App Store) and sign in with the same account.
   Turn it on.
3. **On the office PC:** start Sampati the normal way (local only, no `--lan` needed):

   ```powershell
   .venv/Scripts/python tools/start.py
   ```

4. **Give it a secure address inside your VPN.** In a second PowerShell window on the office PC:

   ```powershell
   tailscale serve --bg 8000
   ```

   It prints an address like `https://office-pc.your-tailnet.ts.net`. Only devices signed in to your
   Tailscale account can open it. It is HTTPS, so the login also survives a page reload.
   (Tailscale asks you once to switch on HTTPS certificates for your account; say yes. If the command
   differs on your version, run `tailscale serve --help`.)
5. **On your phone:** with Tailscale on, open that `https://...ts.net` address and sign in to Sampati.

## To stop remote access

```powershell
tailscale serve reset
```

Or switch Tailscale off on the PC. Sampati keeps working in the office.

## Rules to keep

- Never use `tailscale funnel`. Funnel puts the site on the public internet.
- Never forward port 8000 on the office router.
- Remove a phone from the Tailscale admin page when the person leaves.
- Add other people (supervisors) as users of your Tailscale account, never by sharing your login.
