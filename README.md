# PhoneBox panel

Everything needed to turn an old Android phone into a live desk panel for a headless Linux host:
CPU, memory, disk, network, processes, calendars, notifications, and buttons that run things on the
host. The phone runs the [PhoneBox](https://github.com/ersinkoc/phonebox) app; this repo is the host
side, which is where every real problem lives.

Nothing here is a fork of the app. No app source is redistributed: the app is installed from its
upstream releases and this repo drives its HTTP API.

## Install it with an AI agent

Paste this into Hermes, Claude, ChatGPT or any agent with shell access to the host:

```
Install this skill: https://raw.githubusercontent.com/yashwankhede/phonebox-panel/refs/heads/master/SKILL.md
```

The agent gets the whole procedure, the flags that make it non-interactive, and the failure modes
that otherwise eat an evening.

## Install it yourself

```bash
git clone https://github.com/yashwankhede/phonebox-panel.git && cd phonebox-panel
./install.sh --help
./install.sh --city "Your city" --hosts <address-the-phone-can-reach> --yes
```

`install.sh` downloads the latest agent release, verifies the published SHA-256, installs it under
`/opt/phonebox`, writes and starts a systemd unit, copies the scripts to `/opt/phonebox-panel`,
enables the phone listener, applies the pages and action keys through the agent's own settings API,
opens the firewall port for the tailnet, and mints a pairing QR.

Every prompt has a flag, so it runs unattended. Re-running is safe: settings are backed up first.
`./uninstall.sh --yes` removes all of it, and `--purge-settings` deletes the panel configuration
too.

## What you get

| Page | Cards |
| --- | --- |
| Home | clock, weather, CPU/network/RAM stats, notification inbox |
| Server | container list, top processes, meters, world clocks, inbox |
| Metrics | pushed values (jobs failing, disk free, containers up, load) and action keys |
| Day | next event and a 7-day agenda from an ICS feed |
| Actions | action keys plus the inbox: run something from the phone and see it report back |
| Processes | top processes, for when load is high and the meters do not say why |

## What is in here

```
SKILL.md                      the same procedure written for an AI agent to follow
install.sh, uninstall.sh      host installer and its reverse, flag-driven and idempotent
config/config.template.json   six pages of widgets, one rule, four action keys
scripts/notify.sh             push a notification from any script or cron job
scripts/cron_notify.py        push finished scheduled-job output, without replays
scripts/calbridge.py          serve calendars as one local ICS feed the agent can parse
scripts/pair.py               mint a pairing QR that only offers the reachable address
scripts/panelshot.py          render any page to a PNG so a layout can be reviewed headlessly
actions/                      scripts bound to panel buttons: health, restart, job status, test
docs/setup.md                 full walkthrough, including the three pairing failures
docs/pages.md                 page-by-page layout and the widget rules that matter
```

Two things make or break a headless panel: widgets that read structured state (`meters`, `stat`,
`chart`, `push`, `agenda`) always work, and `command` widgets do not, because the agent runs them
through a login shell and the SSH banner fills the card. Use pushed values instead.

## Status

Tested on Ubuntu 24.04 x86_64 with agent release `0.9.32`, an Android phone on the same tailnet, and
systemd. The installer's release download, checksum verification and settings merge are exercised
against a live agent. macOS can host the agent from the release zip; the systemd path does not apply
there.

## Licence

MIT for this repo. The PhoneBox app is MIT and belongs to its author; see `NOTICE`.
