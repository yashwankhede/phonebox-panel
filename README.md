# PhoneBox panel setup

A working configuration and glue for [PhoneBox](https://github.com/ersinkoc/phonebox): an old
Android phone turned into a live desk panel for a headless Linux host. The app does the rendering;
this repo is everything around it that the app does not ship with, plus the configuration and the
mistakes that took longest to find.

Nothing here is a fork of the app. The app is installed from the upstream releases; this is the
panel layout, the host-side bridges and the small scripts that make the panel show real work
instead of empty cards.

## What is in here

```
config/config.template.json   settings objects: 6 pages of widgets, rules, action keys, calendars
scripts/notify.sh             push a notification to the panel from any script or cron job
scripts/cron_notify.py        watch scheduled-job output and push each finished run to the panel
scripts/calbridge.py          serve Google calendars as one local ICS feed the agent can parse
scripts/pair.py               mint a pairing QR that only offers the reachable host address
scripts/panelshot.py          render any panel page to a PNG so a layout can be reviewed headlessly
actions/                      scripts bound to panel buttons: health, restart, cron status, test
docs/setup.md                 install, configure, forward, pair, and the pitfalls that bite
docs/pages.md                 what each page holds and which widgets are worth having headless
```

## The panel, page by page

| Page | Cards | Why it exists |
| --- | --- | --- |
| Home | clock, weather, battery, next event, notification inbox | the ambient page: what time it is, what is next, what just happened |
| Server | CPU, memory, disk, network, uptime | the host at a glance |
| Metrics | pushed values (jobs failing, disk free, containers up, load), cron status | the numbers a scheduling agent cannot show any other way |
| Day | agenda from the ICS feed, next up, world clocks | the day, not the machine |
| Actions | action keys plus the inbox | run something from the phone and see it report back |
| Processes | top processes | when something is eating the box |

Two things make or break a headless panel: **widgets that read structured state** (meters, stat,
chart) always work, and **`command` widgets do not**, because the agent runs them through a login
shell and the SSH banner and ANSI codes fill the card. Use pushed values instead.

## Quick start

```bash
# 1. install the agent on the host (from upstream releases, verify the checksum)
# 2. run it under systemd, not setup.sh
# 3. copy the template and set your own values
sudo mkdir -p /opt/phonebox-panel && sudo cp -r . /opt/phonebox-panel
cp config/config.template.json ~/.config/PhoneBox/config.json
# 4. enable the phone listener and pick your city
curl -s 127.0.0.1:8765/api/settings > /tmp/pb.json   # edit lan.enabled, weather.city, then PUT it back
# 5. mint a pairing QR that offers only the address the phone can reach
python3 scripts/pair.py --hosts <host-tailnet-ip>
# 6. wire the action keys and the cron watcher, then push something to prove it
scripts/notify.sh "Panel" "hello from the host"
```

Read `docs/setup.md` before pairing. The pairing payload is the single most common reason a phone
reports "Pairing did not work", and the fix is two lines of Python rather than anything the app
lets you configure.

## Licence

MIT. The PhoneBox app itself is MIT and belongs to its author; see `NOTICE`.
