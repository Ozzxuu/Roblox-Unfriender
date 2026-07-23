#!/usr/bin/env python3
import os
import re
import sys
import time
import random
import logging
from datetime import datetime

try:
    import requests
except ImportError:
    print("The 'requests' module is required:  pip install requests")
    sys.exit(1)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROBLOSECURITY = os.environ.get("ROBLOSECURITY", "").strip()

KEEP = []

DRY_RUN = True

DELAY = 8.0
JITTER = 4.0
BATCH_SIZE = 20
BATCH_PAUSE = 90
INITIAL_BACKOFF = 60
MAX_BACKOFF = 900
MAX_CONSECUTIVE_FLOOD = 5

LOG_FILE = f"unfriend_log_{datetime.now():%Y%m%d_%H%M%S}.txt"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("unfriend")


def parse_ids(items):
    ids = set()
    for it in items:
        s = str(it).strip()
        m = re.search(r"/users/(\d+)", s)
        if m:
            ids.add(int(m.group(1)))
        elif s.isdigit():
            ids.add(int(s))
        else:
            log.warning("Ignored KEEP entry (unknown format): %r", it)
    return ids


def build_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) unfriend-script",
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://www.roblox.com",
        "Referer": "https://www.roblox.com/",
    })
    s.cookies.set(".ROBLOSECURITY", ROBLOSECURITY, domain=".roblox.com")
    return s


def get_csrf(session):
    r = session.post("https://auth.roblox.com/v2/logout")
    token = r.headers.get("x-csrf-token")
    if not token:
        raise RuntimeError(
            "Could not get an X-CSRF-TOKEN "
            "(invalid or expired .ROBLOSECURITY cookie?)."
        )
    session.headers["X-CSRF-TOKEN"] = token
    log.info("X-CSRF-TOKEN acquired.")
    return token


def get_me(session):
    r = session.get("https://users.roblox.com/v1/users/authenticated", timeout=30)
    if r.status_code == 401:
        raise RuntimeError("Invalid or expired .ROBLOSECURITY cookie (401).")
    r.raise_for_status()
    me = r.json()
    log.info("Logged in as: %s (@%s) - ID %s",
             me.get("displayName"), me.get("name"), me.get("id"))
    return me["id"]


def get_friends(session, user_id):
    r = session.get(
        f"https://friends.roblox.com/v1/users/{user_id}/friends", timeout=30
    )
    r.raise_for_status()
    data = r.json().get("data", [])
    log.info("%d friends found.", len(data))
    return data


FLOOD_HINTS = ("too many", "try again", "flood", "slow down",
               "rate limit", "too fast")


def try_unfriend(session, target_id):
    url = f"https://friends.roblox.com/v1/users/{target_id}/unfriend"
    try:
        r = session.post(url, timeout=30)
    except requests.RequestException as e:
        return ("error", None, str(e))

    if r.status_code == 200:
        return ("ok", 200, "")

    body = (r.text or "")[:300]
    low = body.lower()

    if r.status_code == 429 or any(h in low for h in FLOOD_HINTS):
        return ("flood", r.status_code, body)

    if r.status_code == 403:
        new_token = r.headers.get("x-csrf-token")
        if new_token and new_token != session.headers.get("X-CSRF-TOKEN"):
            session.headers["X-CSRF-TOKEN"] = new_token
            return ("csrf", 403, body)
        if r.headers.get("rblx-challenge-id") or "bound" in low or "challenge" in low:
            return ("challenge", 403, body)

    return ("error", r.status_code, body)


def main():
    log.info("=== Log file: %s ===", LOG_FILE)

    if not ROBLOSECURITY:
        log.error("Missing cookie. Set it first:")
        log.error('  bash/zsh   :  export ROBLOSECURITY="_|WARNING...|_CAEa..."')
        log.error('  fish       :  set -x ROBLOSECURITY "_|WARNING...|_CAEa..."')
        log.error('  PowerShell :  $env:ROBLOSECURITY = "_|WARNING...|_CAEa..."')
        sys.exit(1)

    keep = parse_ids(KEEP)
    log.info("KEEP (protected): %s", sorted(keep) or "none")
    log.info("Mode: %s", "DRY-RUN (simulation)" if DRY_RUN else "LIVE (real deletion)")

    session = build_session()
    me_id = get_me(session)
    keep.add(me_id)

    friends = get_friends(session, me_id)
    targets = [f for f in friends if f["id"] not in keep]
    kept = [f for f in friends if f["id"] in keep]

    log.info("%d to remove, %d kept.", len(targets), len(kept))
    for f in kept:
        log.info("   [KEPT] %s (@%s) - ID %s",
                 f.get("displayName"), f.get("name"), f["id"])

    if DRY_RUN:
        log.info("---- DRY-RUN: friends that WOULD be removed ----")
        for f in targets:
            log.info("   - %s (@%s) - ID %s",
                     f.get("displayName"), f.get("name"), f["id"])
        log.info("Nothing was removed. Set DRY_RUN=False to proceed.")
        return

    if not targets:
        log.info("Nothing to remove.")
        return

    print(f"\n⚠️  You are about to remove {len(targets)} friends "
          f"(this cannot be undone).")
    if input('   Type "YES" to confirm: ').strip() != "YES":
        log.info("Cancelled by user.")
        return

    get_csrf(session)
    ok = fail = 0
    backoff = INITIAL_BACKOFF
    consecutive_flood = 0
    since_break = 0
    total = len(targets)
    i = 0

    while i < total:
        f = targets[i]
        name = f.get("name")
        log.info("[%d/%d] Removing %s (@%s)...",
                 i + 1, total, f.get("displayName"), name)

        status, code, body = try_unfriend(session, f["id"])

        if status == "ok":
            ok += 1
            since_break += 1
            consecutive_flood = 0
            backoff = INITIAL_BACKOFF
            log.info("   [OK] %s (ID %s)", name, f["id"])
            i += 1

        elif status == "csrf":
            log.info("   Stale X-CSRF-TOKEN -> refreshed, retrying.")
            continue

        elif status == "flood":
            consecutive_flood += 1
            if consecutive_flood >= MAX_CONSECUTIVE_FLOOD:
                log.error("Roblox is blocking further actions (extended timeout) "
                          "after %d rate-limits in a row. STOPPING at %d/%d removed.",
                          consecutive_flood, ok, total)
                log.error("=> Simply re-run the script later (e.g. in 1h): it "
                          "re-fetches the friend list and resumes automatically.")
                break
            log.warning("   [FLOOD/TIMEOUT] Rate-limited by Roblox (HTTP %s, "
                        "%d in a row). Pausing %ds before retrying the same user...",
                        code, consecutive_flood, backoff)
            time.sleep(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF)
            continue

        elif status == "challenge":
            log.error("   [CHALLENGE] Roblox requires a security check "
                      "(bound-auth/HBA) that this script cannot pass -> use the "
                      "browser console method instead (see README). STOPPING. "
                      "Response: %s", body)
            break

        else:
            fail += 1
            since_break += 1
            log.error("   [X] Failed (HTTP %s) on %s (ID %s): %s",
                      code, name, f["id"], body)
            i += 1

        if i < total:
            if since_break >= BATCH_SIZE:
                log.info("   --- Long pause: %ds after %d actions (anti-flood) ---",
                         BATCH_PAUSE, since_break)
                since_break = 0
                time.sleep(BATCH_PAUSE)
            else:
                time.sleep(DELAY + random.uniform(0, JITTER))

    log.info("Done: %d removed, %d failed out of %d. Log: %s",
             ok, fail, total, LOG_FILE)
    if ok < total and consecutive_flood < MAX_CONSECUTIVE_FLOOD:
        log.info("Some friends may remain: re-run the script to continue.")


if __name__ == "__main__":
    main()
