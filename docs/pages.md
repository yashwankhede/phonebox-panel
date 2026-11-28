# Pages and widgets

Six pages, one 12x6 grid each. The layout below is what `config/config.template.json` contains;
adapt the keys and titles to your own host. Widget geometry matters: a widget at `y=4 h=4` runs off
the bottom of the grid, and anything sharing a cell is drawn over rather than laid out beside.

## Home

```
clock        x0 y0 w6 h4    status, weather, date on one card
stat cpu     x6 y0 w3 h2
stat net     x9 y0 w3 h2
stat ram     x6 y2 w3 h2
inbox        x9 y2 w3 h4    whatever a script pushed most recently
```

The ambient page: time, temperature, what the machine is doing, and the last three things that
happened. `inbox` is the reason this page earns its place. Anything else can be one tap away.

## Server

```
docker       x0 y0 w6 h4    container list, stopped ones shown, control left off
topprocs     x6 y0 w3 h3    sorted by CPU
inbox        x9 y0 w3 h3
meters       x6 y3 w6 h3    CPU, memory, disk, swap as gauges
worldclock   x0 y4 w6 h2    zones you actually care about, as Label=Area/City lines
```

`docker` with `control: false` is a read-only view. Turning control on gives the panel the ability
to stop containers, which is the same class of power as an action key: fine when you meant it,
surprising otherwise.

## Metrics

```
label        x0 y0 w12 h1
push cronfail    x0 y1 w3 h2    jobs currently failing
push diskfree    x3 y1 w3 h2    GB free on /
push containers  x6 y1 w3 h2    containers up
push load        x9 y1 w3 h2    load average, big style
shortcuts        x0 y3 w6 h3    two action keys
inbox            x6 y3 w6 h3
```

Every card here is a pushed value, which is how a headless host shows numbers the app has no
native widget for. Publish with `POST /api/push/<key>` and read back with `GET /api/push/<key>` to
prove the publisher works. `style: auto` picks a sensible rendering; `big` is for one number that
should be readable across a desk.

## Day

```
label        x0 y0 w12 h1
nextup       x0 y1 w6 h2    the next event, from the ICS feed
agenda       x0 y3 w7 h3    7 days, with locations
inbox        x7 y3 w5 h3
```

Fed by `scripts/calbridge.py`. The agent parses ICS itself, so a local feed is all it needs; the
URL may be plain loopback HTTP.

## Actions

```
label        x0 y0 w12 h1
shortcuts    x0 y1 w8 h4    six keys, three columns
inbox        x8 y1 w4 h4
```

Each key runs a script on the host as root, so keep the list to reviewed scripts. Order: add one
key, tap it, read the notification it produces. A key that does not report back is a key that did
not run, and the panel cannot tell you the difference.

## Processes

```
processes    x0 y0 w12 h6
```

The escape hatch when load is high and the meters page does not say why.

## Widget rules that save an evening

- Structured-state widgets (`meters`, `stat`, `chart`, `push`, `agenda`) always work headless.
- `command` widgets do not: the agent runs them through a login shell, so the SSH banner and ANSI
  codes fill the card. Use `push` instead.
- Widgets for desktop things (volume, media, brightness, power plans, window layouts, trackpad) and
  services you do not run (Home Assistant, Plex, Immich, consoles, Steam, Discord, OBS) stay empty.
  Empty is not broken.
- The panel boots on the page the phone last used. A rule with `whileActive` can hold it on a page,
  which is the answer when the panel seems stuck; long-press a page dot to get back to the overview.
