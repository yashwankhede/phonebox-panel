#!/usr/bin/env python3
"""Push finished scheduled-job runs to the PhoneBox desk panel.

Many schedulers (Hermes cron among them) write one markdown file per run under a per-job
directory. This watcher notices new files and pushes a short notification to the panel, so
results land on the desk instead of only in a chat app. Runs with nothing to say are skipped so
the inbox stays useful.

Environment:
  CRON_OUTPUT_DIR   where run output is written (default ~/.hermes/cron/output)
  CRON_STATE_FILE   highest mtime already pushed (default next to this script, .cron-notify-state.json)
  PHONEBOX_CONFIG   panel settings file (default ~/.config/PhoneBox/config.json)
  PHONEBOX_AGENT    agent base URL (default http://127.0.0.1:8765)
"""
import json
import os
import re
import sys
import time
import urllib.request

HOME = os.path.expanduser("~")
OUTPUT_DIR = os.environ.get("CRON_OUTPUT_DIR", os.path.join(HOME, ".hermes", "cron", "output"))
STATE_FILE = os.environ.get("CRON_STATE_FILE",
                            os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                         ".cron-notify-state.json"))
PB_CFG = os.environ.get("PHONEBOX_CONFIG", os.path.join(HOME, ".config", "PhoneBox", "config.json"))
AGENT = os.environ.get("PHONEBOX_AGENT", "http://127.0.0.1:8765")
POLL_SEC = 30
MAX_BODY = 220


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def panel_token():
    with open(PB_CFG) as f:
        return json.load(f)["lan"]["token"]


def notify(title, body):
    req = urllib.request.Request(
        f"{AGENT}/api/notify",
        data=json.dumps({"title": title, "body": body}).encode(),
        method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {panel_token()}"},
    )
    urllib.request.urlopen(req, timeout=10).read()


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {"since": time.time()}


def save_state(st):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, STATE_FILE)


def parse_run(path):
    with open(path, errors="replace") as f:
        text = f.read()
    name = re.search(r"^# Cron Job:\s*(.+)$", text, re.M)
    raw_name = name.group(1).strip() if name else os.path.basename(os.path.dirname(path))
    failed = raw_name.endswith("(FAILED)")
    clean_name = raw_name.replace("(FAILED)", "").strip()

    status = re.search(r"^\*\*Status:\*\*\s*(.+)$", text, re.M)
    if status:
        st = status.group(1).strip()
    elif failed:
        st = "error"
    else:
        st = "ok"
    # agent runs put the real answer under "## Response"; script runs put it after "---"
    body = ""
    if "## Response" in text:
        body = text.split("## Response", 1)[1]
    elif re.search(r"^---$", text, re.M):
        body = re.split(r"^---$", text, flags=re.M)[-1]
    body = " ".join(body.split()).strip("`").strip()
    if not body and failed:
        # failed runs often have no response section; fall back to the last paragraph
        tail = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
        body = " ".join(tail[-2:])
    body = body.strip().strip("`").strip()
    return clean_name, st, body


def scan(since):
    newest = since
    fresh = []
    for root, _dirs, files in os.walk(OUTPUT_DIR):
        for fn in files:
            if not fn.endswith(".md"):
                continue
            p = os.path.join(root, fn)
            try:
                m = os.path.getmtime(p)
            except OSError:
                continue
            newest = max(newest, m)
            if m > since:
                fresh.append((m, p))
    fresh.sort()
    return fresh, newest


def deliver(fresh):
    sent = 0
    for _m, path in fresh:
        name, status, body = parse_run(path)
        low = status.lower()
        if low.startswith("silent"):
            continue
        if low.startswith("error") or "failed" in low:
            title = f"\u274c {name}"
        else:
            title = f"\u2705 {name}"
        text = status if not body else f"{status} \u00b7 {body}"
        notify(title, text[:MAX_BODY])
        log(f"sent: {title} :: {text[:80]}")
        sent += 1
    return sent


def main():
    once = "--once" in sys.argv
    reset = "--reset" in sys.argv
    st = load_state()
    if reset:
        st = {"since": time.time()}
        save_state(st)
        log("state reset to now")
        return
    log(f"watching {OUTPUT_DIR} (since {time.strftime('%H:%M:%S', time.localtime(st['since']))})")
    while True:
        try:
            fresh, newest = scan(st["since"])
            if fresh:
                # skip the very first sweep after a restart-less start if the backlog is huge
                if len(fresh) > 20:
                    log(f"backlog of {len(fresh)} runs, marking as seen without notifying")
                else:
                    deliver(fresh)
            if newest > st["since"]:
                st["since"] = newest
                save_state(st)
        except Exception as exc:
            log(f"error: {exc}")
        if once:
            return
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
