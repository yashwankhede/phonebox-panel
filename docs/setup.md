# Setup

Fast path:

```bash
./install.sh --city "Your city" --hosts <address-the-phone-can-reach> --yes
```

That is everything below, automated: agent download and checksum, systemd unit, scripts, settings,
firewall, pairing QR. The rest of this file is what the installer does and how to do it by hand when
a step fails.

Tested on Ubuntu 24.04 with an old Android phone on the same tailnet. The agent is a .NET service
that serves a dashboard on `127.0.0.1:8765` and a TLS listener on `0.0.0.0:8766` for the phone.

## 1. Install the agent

```bash
curl -s https://api.github.com/repos/ersinkoc/phonebox/releases/latest   # find the linux-x64 zip
sha256sum -c <(grep linux-x64 SHA256SUMS-<ver>.txt)
sudo mkdir -p /opt/phonebox && sudo cp -a extracted/. /opt/phonebox/
sudo chmod +x /opt/phonebox/PhoneBoxAgent
```

Run it under systemd rather than `setup.sh`, so the install is visible and reversible:

```ini
[Unit]
Description=PhoneBox agent
After=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/phonebox
Environment=HOME=/root
ExecStart=/opt/phonebox/PhoneBoxAgent
Restart=always

[Install]
WantedBy=multi-user.target
```

Do not run `PhoneBoxAgent --help`: it ignores the flag and starts serving in the foreground.

## 2. Configure it headlessly

Everything is one settings object. Read it, change fields, put the whole object back. Unknown keys
are silently dropped, so read it again to prove the write landed.

```bash
curl -s 127.0.0.1:8765/api/settings > /tmp/pb.json
# edit:
#   lan.enabled   = true       the phone listener is off by default
#   display.hour12 = true      unless you actually want 24-hour time
#   weather.city  = "Your city"
curl -s -X PUT 127.0.0.1:8765/api/settings -H 'Content-Type: application/json' -d @/tmp/pb.json
```

Copy `config/config.template.json` over `~/.config/PhoneBox/config.json` for the pages, rules and
action keys used in this repo. The template has tokens blanked; the agent fills `lan.token` and
`lan.webhookToken` when the listener is first enabled.

## 3. Reachability, the part that actually fails

Three separate things block the phone, and each looks identical from the phone: "pairing did not
work".

**The agent binds IPv4 only.** It tries `http://[::]:<port>` and falls back to `0.0.0.0`. On a
dual-stack tailnet the phone then has no IPv6 route to it. Forward it:

```ini
# phonebox-v6.service
[Service]
ExecStart=/usr/bin/socat TCP6-LISTEN:8766,bind=[<your-tailnet-v6>],fork,reuseaddr TCP4:127.0.0.1:8766
Restart=always
```

TLS stays end to end, so the fingerprint in the QR still matches.

**The firewall passes IPv4 only.** A `allow from 100.64.0.0/10` rule is IPv4. Add one for the
interface:

```bash
ufw allow in on tailscale0 to any port 8766 proto tcp
```

**The pairing payload lists every interface.** On a Docker host that is a pile of bridges before it
ever reaches the tailnet address, and the app stops after roughly eight candidates. The app cannot
be told which host to offer (`hosts=` query parameter, JSON body and `lan.hosts` are all ignored),
so mint the QR yourself:

```bash
python3 scripts/pair.py --hosts 100.64.0.5
```

It POSTs `/api/pair/start`, rewrites the `h=` parameter to the address you passed, and redraws the
QR with `segno`. Never use the dashboard's own "pair a phone" button; it re-emits the full
unreachable list.

The payload expires in a few minutes and each `/api/pair/start` invalidates the previous attempt,
so mint once per handoff and include the `link:` line it prints as a copyable fallback for a failed
scan.

```bash
# segno is the only dependency, and system pip is usually PEP 668 managed
python3 -m venv ~/.venvs/qr && ~/.venvs/qr/bin/pip install segno
~/.venvs/qr/bin/python scripts/pair.py --hosts 100.64.0.5
```

## 4. Prove the pairing, do not assume it

```bash
curl -s 127.0.0.1:8765/api/phones                  # the device should appear, via: Wi-Fi
openssl s_client -connect 127.0.0.1:8766 </dev/null 2>/dev/null | openssl x509 -noout -fingerprint -sha256
#   ^ this must equal the fingerprint carried in the QR
tcpdump -i any -n 'tcp port 8766'                  # truth about whether the phone dialled in
```

`adb connect <phone>:5555` is not a reachability test, wireless debugging has to be on for that. Use
`tailscale ping <phone-ip>` to check the path.

## 5. Pages, and getting edits onto the phone

Pages live in the same settings object. Each page is one 12x6 grid; widgets carry `x`, `y`, `w`,
`h` and `options`. Read the app's own catalogue rather than writing widget JSON from memory:

```bash
curl -s 127.0.0.1:8765/api/catalog | python3 -c "import json,sys; d=json.load(sys.stdin); \
print(len(d['widgets'])); [print(w['type'], w['w'], w['h'], [o['key'] for o in w.get('options',[])]) for w in d['widgets']]"
```

Two failures pass every API check and are only visible in the rendered grid: widgets claiming the
same cells (the later one draws over the earlier, hiding it) and a `command` card printing a shell
banner instead of a value. Check the geometry in code, assert `x + w <= 12` and `y + h <= 6`, then
render the page and look at it:

```bash
python3 scripts/panelshot.py server /tmp/server.png 2400x1080
```

The panel boots on the page the phone last used, so a plain screenshot cannot choose a page; the
script clicks the page dot. The dot list is offset (the first dot is the all-pages overview and has
no title), so a page's index is not its position among titled dots. If the PNG shows a grid of page
thumbnails you got the overview; shoot again with a different index.

**Edits do not reach the phone by themselves.** The app's WebView caches the config, so the phone
keeps drawing the old layout, including widgets you deleted, until it reloads:

```bash
curl -s -X POST 127.0.0.1:8766/api/refresh -H "Authorization: Bearer <lan.token>"
```

If it still looks stale, close and reopen the app on the phone.

## 6. Wire work into the panel

Order that avoids rework: notifications first (fastest to verify and they make every later step
visible), then calendar, then action keys.

**Notifications.** The LAN listener has its own token at `lan.token`:

```bash
scripts/notify.sh "Build finished" "release 1.4.2 published"
```

Values go to `POST /api/push/<key>` with `{"value": 12, "unit": "GB", "title": "Disk free"}` and
read back with `GET /api/push/<key>`, which is how a publisher is proven instead of assumed.

**Scheduled job results.** `scripts/cron_notify.py` polls the job output directory, pushes
everything except silent runs, and keeps the highest mtime seen in a state file so restarts do not
replay history.

**Calendar.** `scripts/calbridge.py` serves Google calendars as one local ICS feed on
`127.0.0.1:8799/cal.ics`; register that URL under `calendars` in the settings and the agenda widgets
light up. It refreshes the access token from a stored refresh token and caches for five minutes.

**Action keys.** `settings.shortcuts` entries with a `cmd` run on the **host as root**. That is
remote code execution from a phone, so keep the set a fixed allowlist of reviewed scripts, never a
free shell, and say so out loud before enabling it. Test the runner with
`POST /api/shortcuts/test {"cmd": "/path/to/script.sh"}`. A 200 from that endpoint is not proof of
execution, so put a side effect in the test script and check for it.

## Limits worth stating up front

The panel is not a chat surface and not an approval surface. The app integrates exactly five agent
runtimes (`claude`, `codex`, `opencode`, `antigravity`, `cursor`) by writing hooks into their config
files; if your agent is anything else, those cards cannot light up honestly. Replace them with
pushed values and rules, which need nothing from runtime detection.

A headless host has no desktop, so volume, media, brightness, power plans, window layouts and
trackpad stay empty, as do widgets for services you do not run (Home Assistant, Plex, Immich, game
consoles, Steam, Discord, OBS).

Notifications have no server-side clear: events are delivered per client, `GET /api/state` shows
`events: []` while the phone still lists old entries, and the card has to be cleared on the phone.
