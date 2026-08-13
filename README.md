# Roblox Unfriender

Bulk-remove all your Roblox friends — except the ones you want to keep.

Two methods are provided:

| Method | File | Pros | Cons |
|---|---|---|---|
| **Python script** (recommended) | `roblox_unfriend_all.py` | Dry-run mode, logging, resumable, auto rate-limit handling | Requires your `.ROBLOSECURITY` cookie |
| **Browser console** | `console_unfriender.js` | No cookie handling, works even if Roblox requires bound-auth (HBA) | Runs in a DevTools tab you must keep open |

## Features

- **Keep list** — friends you list in `KEEP` are never removed. Accepts profile URLs *or* raw user IDs.
- **Dry-run by default** — the Python script only *shows* who would be removed until you explicitly enable real deletion.
- **Rate-limit / flood aware** — Roblox limits this endpoint (~10/min) and temporarily blocks accounts that chain too many social actions. The script paces itself (delay + random jitter, long pause every 20 actions) and backs off exponentially when Roblox pushes back.
- **Resumable** — if Roblox times you out, just re-run the script later: it re-fetches your friend list and continues where it left off.
- **Logged** — every action is written to `unfriend_log_<timestamp>.txt`.

## Method 1 — Python script

### Requirements

- Python 3.8+
- `pip install requests`

### Setup

1. Get your `.ROBLOSECURITY` cookie: log in to roblox.com, open DevTools (F12) → Storage/Application → Cookies → copy the value of `.ROBLOSECURITY`.

   > ⚠️ **This cookie grants full access to your account.** Never share it, never commit it, never paste it anywhere public. When you are done, invalidate it: Roblox → Settings → Security → **Sign out of all other sessions**.

2. Set it as an environment variable (never hardcode it in the file):

   ```bash
   # Linux / macOS (bash/zsh)
   export ROBLOSECURITY="_|WARNING:-DO-NOT-SHARE-THIS...|_CAEa..."
   ```

   ```powershell
   # Windows (PowerShell)
   $env:ROBLOSECURITY = "_|WARNING:-DO-NOT-SHARE-THIS...|_CAEa..."
   ```

3. Edit the `KEEP` list at the top of the script with the friends you want to **keep**. URLs and IDs both work, mix them freely:

   ```python
   KEEP = [
       "https://www.roblox.com/users/123456789/profile",
       "https://www.roblox.com/fr/users/111222333/profile",  # localized URLs work too
       987654321,  # raw ID
   ]
   ```

### Run

```bash
python roblox_unfriend_all.py
```

The first run is a **dry-run**: it prints who would be removed and who is kept, and deletes nothing. Review the list, then set `DRY_RUN = False` in the script and run it again. You will be asked to type `YES` to confirm before anything is deleted.

### Tuning

All pacing knobs are at the top of the script:

| Setting | Default | Meaning |
|---|---|---|
| `DELAY` | `8.0` | Base delay between two removals (seconds) |
| `JITTER` | `4.0` | Random extra delay added on top |
| `BATCH_SIZE` | `20` | Removals before taking a long break |
| `BATCH_PAUSE` | `90` | Length of that break (seconds) |
| `MAX_CONSECUTIVE_FLOOD` | `5` | Stop cleanly after this many rate-limits in a row |

If Roblox still times you out, raise `DELAY` and `BATCH_PAUSE`, or just re-run later — the script resumes automatically.

## Method 2 — Browser console

Use this if the Python script reports a `[CHALLENGE]` error (Roblox demanding a security check the script can't pass), or if you simply prefer not to touch your cookie.

1. Log in to roblox.com.
2. Edit the `KEEP` set at the top of `console_unfriender.js` with the user **IDs** to keep.
3. Open DevTools (F12) → **Console**, paste the whole script, press Enter.
4. Keep the tab open until it prints `Done`.

The browser attaches your cookies and auth tokens automatically, so there is nothing sensitive to copy around.

## FAQ

**How long does it take?**
Roughly 6 removals per minute, plus a 90 s pause every 20. A few hundred friends ≈ an hour. This is intentional — going faster gets your account temporarily blocked from social actions.

**Is this allowed?**
It only calls Roblox's own public API (the same call the "Unfriend" button makes), at a human-ish pace. Still, automation is a grey area under Roblox's Terms of Use — use at your own risk.

**Can removed friends be restored?**
No. Unfriending is immediate and there is no undo — you would have to send a new friend request. That's what the dry-run and the keep list are for.

# AI usage

This repository was corrected by Claude (README.md and Codebase).
