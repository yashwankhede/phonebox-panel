#!/usr/bin/env python3
"""Serve one or more Google calendars as a single ICS feed for the PhoneBox panel.

The PhoneBox agent parses ICS itself, so a small local feed is all the panel
needs: register http://127.0.0.1:8799/cal.ics under calendars and the agenda
and next-up widgets light up.

Runs on 127.0.0.1:8799, loopback only. Refreshes the Google access token from
the stored refresh token, caches the feed for CACHE_SEC.
"""
import datetime as dt
import json
import os
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN_PATH = os.environ.get("GOOGLE_TOKEN_PATH", os.path.expanduser("~/.hermes/google_token.json"))
PORT = 8799
CACHE_SEC = 300
WINDOW_PAST_DAYS = 1
WINDOW_FUTURE_DAYS = 21

_lock = threading.Lock()
_cache = {"at": 0.0, "ics": None, "n": 0}


def _load_token():
    with open(TOKEN_PATH) as f:
        return json.load(f)


def _save_token(tok):
    tmp = TOKEN_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(tok, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, TOKEN_PATH)


def access_token():
    tok = _load_token()
    expiry = tok.get("expiry") or ""
    needs = True
    if expiry:
        try:
            exp = dt.datetime.fromisoformat(expiry.replace("Z", "+00:00"))
            needs = exp - dt.timedelta(seconds=120) <= dt.datetime.now(dt.timezone.utc)
        except ValueError:
            needs = True
    if not needs:
        return tok["token"]
    body = urllib.parse.urlencode({
        "client_id": tok["client_id"],
        "client_secret": tok["client_secret"],
        "refresh_token": tok["refresh_token"],
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=body,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    new = json.load(urllib.request.urlopen(req, timeout=20))
    tok["token"] = new["access_token"]
    tok["expiry"] = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=new.get("expires_in", 3600))).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    _save_token(tok)
    return tok["token"]


def api(url, token):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    return json.load(urllib.request.urlopen(req, timeout=25))


def visit(node):
    """Walk Google's JSON, yielding the Python objects that hold calendar fields."""
    if isinstance(node, str):
        return
    yield node
    if isinstance(node, dict):
        for v in node.values():
            yield from visit(v)
    elif isinstance(node, list):
        for v in node:
            yield from visit(v)


def looks_like_event(o):
    return ("start" in o and "end" in o) or ("startTime" in o and "endTime" in o) or "start_date" in o


def esc(text):
    return (str(text or "").replace("\\", "\\\\").replace(";", r"\;")
            .replace(",", r"\,").replace("\n", r"\n"))


def fold(line):
    out = []
    while len(line) > 73:
        out.append(line[:73])
        line = " " + line[73:]
    out.append(line)
    return "\r\n".join(out)


def ics_dt(value):
    if isinstance(value, dict):
        if value.get("dateTime"):
            d = dt.datetime.fromisoformat(value["dateTime"].replace("Z", "+00:00"))
            return d.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ"), False
        if value.get("date"):
            d = dt.date.fromisoformat(value["date"])
            return d.strftime("%Y%m%d"), True
    return None, None


def build_ics():
    token = access_token()
    now = dt.datetime.now(dt.timezone.utc)
    tmin = (now - dt.timedelta(days=WINDOW_PAST_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    tmax = (now + dt.timedelta(days=WINDOW_FUTURE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")

    cals = api("https://www.googleapis.com/calendar/v3/users/me/calendarList", token)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Friday//PhoneBox bridge//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{os.environ.get('CAL_NAME', 'Home')}"]
    n = 0
    for c in cals.get("items", []):
        cid = c.get("id")
        if not cid or c.get("selected") is False:
            continue
        if c.get("accessRole") not in ("owner", "writer", "reader"):
            continue
        q = urllib.parse.urlencode({
            "timeMin": tmin, "timeMax": tmax, "singleEvents": "true",
            "orderBy": "startTime", "maxResults": "250",
        })
        url = f"https://www.googleapis.com/calendar/v3/calendars/{urllib.parse.quote(cid, safe='')}/events?{q}"
        try:
            events = api(url, token)
        except Exception as exc:                      # one bad calendar must not kill the feed
            print(f"skip {cid}: {exc}", flush=True)
            continue
        for e in events.get("items", []):
            if e.get("status") == "cancelled":
                continue
            start, all_day = ics_dt(e.get("start") or {})
            end, _ = ics_dt(e.get("end") or {})
            if not start:
                continue
            uid = f"{e.get('id','x')}@phonebox-bridge"
            lines.append("BEGIN:VEVENT")
            lines.append(fold(f"UID:{uid}"))
            lines.append(f"DTSTAMP:{now.strftime('%Y%m%dT%H%M%SZ')}")
            if all_day:
                lines.append(f"DTSTART;VALUE=DATE:{start}")
                if end:
                    lines.append(f"DTEND;VALUE=DATE:{end}")
            else:
                lines.append(f"DTSTART:{start}")
                if end:
                    lines.append(f"DTEND:{end}")
            lines.append(fold(f"SUMMARY:{esc(e.get('summary') or '(no title)')}"))
            if e.get("location"):
                lines.append(fold(f"LOCATION:{esc(e['location'])}"))
            if e.get("description"):
                lines.append(fold(f"DESCRIPTION:{esc(e['description'][:800])}"))
            lines.append(f"CATEGORIES:{esc(c.get('summary') or 'Calendar')}")
            lines.append("END:VEVENT")
            n += 1
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n", n


def cached_ics():
    with _lock:
        if _cache["ics"] and time.time() - _cache["at"] < CACHE_SEC:
            return _cache["ics"], _cache["n"]
        try:
            ics, n = build_ics()
            _cache.update(at=time.time(), ics=ics, n=n)
            return ics, n
        except Exception as exc:
            print(f"refresh failed: {exc}", flush=True)
            if _cache["ics"]:
                return _cache["ics"], _cache["n"]
            raise


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] not in ("/cal.ics", "/calendar.ics", "/"):
            self.send_error(404)
            return
        try:
            body, n = cached_ics()
        except Exception as exc:
            self.send_error(500, str(exc))
            return
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/calendar; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
        print(f"served {n} events to {self.client_address[0]}", flush=True)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"calendar bridge on 127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()