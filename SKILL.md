---
name: phonebox-panel
description: Use when an old Android phone should become a live desk panel for a Linux host (PhoneBox): install, configure, pair, and fill the pages with real data.
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [phonebox, android, desk-panel, monitoring, systemd]
    related_skills: [service-health-monitoring, android-phone-control]
---

# PhoneBox phone desk panel

An old Android phone as a live control panel for a headless Linux host: CPU, memory, disk, network,
processes, calendars, notifications and host-side action keys. The phone runs the PhoneBox app
(upstream `ersinkoc/phonebox`, MIT); this skill covers the host side, which is where every real
problem lives.

The agent installs in minutes. Pairing is the hard part, and it fails for three unrelated reasons
that all look identical from the phone. Read Pitfalls before touching anything.

## Install (one command)

On the host, as root:

```bash
git clone https://github.com/yashwankhede/phonebox-panel.git
cd phonebox-panel
./install.sh --city "Your city" --hosts <address-the-phone-can-reach> --yes
```

`install.sh` downloads the latest agent release, verifies its published SHA-256, installs it under
`/opt/phonebox`, writes and starts a systemd unit, copies this repo's scripts to
`/opt/phonebox-panel`, enables the phone listener, applies the pages/rules/action keys through the
agent's own settings API, allows the port in ufw, and mints a pairing QR.

Every option has a flag, so an agent can run it without a prompt: `--city`, `--hosts`, `--24h`,
`--prefix`, `--panel-dir`, `--skip-agent`, `--yes`, `--dry-run`. Re-running is safe: settings are
backed up first and the unit is rewritten.

Reverse it with `./uninstall.sh --yes` (add `--purge-settings` to delete the panel configuration).

## Pair the phone

Do not use the dashboard's "pair a phone" button. The agent enumerates every local interface and
hands the phone roughly eight candidates (docker bridges first) before it reaches the address that
works, and the app gives up. Mint the QR yourself with the reachable address:

```bash
/opt/phonebox-panel/.venv/bin/python /opt/phonebox-panel/scripts/pair.py --hosts 100.64.0.5
```

It prints `link:` as copyable text and writes a PNG. The payload expires in a few minutes and each
`/api/pair/start` invalidates the previous one, so mint per handoff. Open the app on the phone
before scanning.

Prove the pairing instead of assuming it:

```bash
curl -s 127.0.0.1:8765/api/phones                                  # device appears, via: Wi-Fi
curl -sk -o /dev/null -w '%{http_code}\n' https://<host>:8766/       # 403 means TLS answers
tcpdump -i any -n 'tcp port 8766'                                   # did the phone really dial in
```

## Push things to the panel

```bash
phonebox-notify "Build finished" "release 1.4.2 published"     # needs lan.token, reads it itself
POST /api/push/<key>  {"value": 12, "unit": "GB", "title": "Disk free"}
GET  /api/push/<key>                                            # read back, never assume
```

`scripts/cron_notify.py` pushes finished scheduled-job output (state file stops replays);
`scripts/calbridge.py` serves calendars as one local ICS feed on `127.0.0.1:8799/cal.ics`.

## Customise pages

Pages live in the settings object, one 12x6 grid each. Write them with `GET /api/settings`, edit,
`PUT /api/settings` (unknown keys are silently dropped, so read back). Read the app's own catalogue
for widget types and option keys rather than writing JSON from memory:

```bash
curl -s 127.0.0.1:8765/api/catalog | python3 -c "import json,sys; d=json.load(sys.stdin); \
print(len(d['widgets'])); [print(w['type'], w['w'], w['h'], [o['key'] for o in w.get('options',[])]) for w in d['widgets']]"
```

Two failures pass every API check and are visible only in the rendered grid: widgets claiming the
same cells (the later one draws over the earlier) and a `command` card full of shell banner. Check
`x + w <= 12`, `y + h <= 6` and every pair for overlap in code, then render and look:

```bash
python3 /opt/phonebox-panel/scripts/panelshot.py server /tmp/server.png 2400x1080
```

The panel boots on the page the phone last used, so the script clicks the page dot. The dot list is
offset (the first dot is the all-pages overview and has no title), so an index is not a position
among titled dots; if the PNG shows thumbnails you got the overview, shoot again.

## Pitfalls that cost the most time

1. **The agent binds IPv4 only.** It tries `[::]` then falls back to `0.0.0.0`, so on a dual-stack
   tailnet the phone has no IPv6 route. Forward it with
   `socat TCP6-LISTEN:8766,bind=[<host-v6>],fork,reuseaddr TCP4:127.0.0.1:8766` in its own unit.
   TLS stays end to end, so the pinned fingerprint still matches.
2. **ufw needs an interface rule.** `allow from 100.64.0.0/10` is IPv4 only; add
   `allow in on tailscale0 to any port 8766 proto tcp`.
3. **Pairing payload lists every interface.** See Pair the phone. Up to ~8 candidates, no setting
   controls it (`hosts=` query, JSON body and `lan.hosts` are ignored).
4. **An action key runs as root on the host.** `settings.shortcuts` with a `cmd` is remote code
   execution from a phone: keep a fixed allowlist of reviewed scripts, never a free shell, and say
   so before adding one. `POST /api/shortcuts/test {"cmd": "..."}` returns 400 for `{"id": ...}`,
   and a 200 there is not proof of execution, so have the test script leave a marker.
5. **Page edits do not reach the phone by themselves.** The WebView caches the config, so deleted
   widgets keep drawing. `POST /api/refresh` with the LAN token forces a reload; if it still looks
   stale, close and reopen the app.
6. **Notifications have no server-side clear.** Events are per client, `GET /api/state` shows
   `events: []` while the phone still lists old entries, and the card must be cleared on the phone.

## Limits to state up front

The panel is not a chat or approval surface. The app integrates exactly five agent runtimes
(`claude`, `codex`, `opencode`, `antigravity`, `cursor`) by writing hooks into their configs; if your
agent is anything else, those cards cannot light up honestly. Use pushed values and rules instead,
which need nothing from runtime detection.

A headless host has no desktop, so volume, media, brightness, power plans, window layouts and
trackpad stay empty, as do widgets for services you do not run (Home Assistant, Plex, Immich,
consoles, Steam, Discord, OBS). Empty is not broken.

Widgets that read structured state (`meters`, `stat`, `chart`, `push`, `agenda`) always work
headless. `command` widgets do not: the agent runs them through a login shell, so the SSH banner and
ANSI codes fill the card.

## Files

- `install.sh`, `uninstall.sh` - host installer, every prompt has a flag
- `config/config.template.json` - six pages, the metrics rule, four action keys
- `scripts/` - `notify.sh`, `cron_notify.py`, `calbridge.py`, `pair.py`, `panelshot.py`
- `actions/` - health, service restart, scheduled-job status, end-to-end test key
- `docs/setup.md`, `docs/pages.md` - full walkthrough, page-by-page layout
