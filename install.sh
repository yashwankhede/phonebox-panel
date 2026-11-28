#!/usr/bin/env bash
# PhoneBox panel installer for a headless Linux host.
#
# Installs the PhoneBox agent from its upstream release, verifies the checksum, runs it under
# systemd, drops this repo's scripts into /opt/phonebox-panel, turns on the phone listener and
# mints a pairing QR that only offers an address the phone can actually reach.
#
# Designed to be run by a person or by an AI agent: every prompt has a flag equivalent, nothing
# interactive is required, and re-running it is safe.
#
#   ./install.sh --city "Your city" --hosts 100.64.0.5 --yes
#   ./install.sh --dry-run
set -uo pipefail

PREFIX=/opt/phonebox
PANEL_DIR=/opt/phonebox-panel
AGENT_URL=http://127.0.0.1:8765

CITY=""
HOSTS=""
HOURLY_12=1
ASSUME_YES=0
DRY=0
SKIP_AGENT=0

say()  { printf '%s\n' "$*"; }
step() { printf '\n== %s\n' "$*"; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }
run()  {
  if [ "$DRY" = 1 ]; then printf '[dry-run] %s\n' "$*"; return 0; fi
  "$@"
}

usage() {
  cat <<'EOF'
Usage: install.sh [options]

  --city NAME     weather city shown on the panel (required unless the agent already has one)
  --hosts ADDR    address(es) the phone should try, comma separated, e.g. a tailnet IP
  --24h           use 24-hour clock (default is 12-hour)
  --prefix DIR    agent install dir (default /opt/phonebox)
  --panel-dir DIR where this repo's scripts are copied (default /opt/phonebox-panel)
  --skip-agent    do not download or reinstall the agent, only the panel scripts and settings
  --yes           assume yes for prompts
  --dry-run       print every action without touching the system
  -h, --help      this text
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --city) CITY=${2:-}; shift 2 ;;
    --hosts) HOSTS=${2:-}; shift 2 ;;
    --24h) HOURLY_12=0; shift ;;
    --prefix) PREFIX=${2:-}; shift 2 ;;
    --panel-dir) PANEL_DIR=${2:-}; shift 2 ;;
    --skip-agent) SKIP_AGENT=1; shift ;;
    --yes|-y) ASSUME_YES=1; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option $1 (see --help)" ;;
  esac
done

UNIT=/etc/systemd/system/phonebox.service

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

step "preflight"
[ "$(uname -s)" = Linux ] || die "the hosted agent runs on Linux. On macOS run the agent from the release zip by hand; the rest of this repo still applies."
for c in curl unzip python3 systemctl; do command -v "$c" >/dev/null || die "missing dependency: $c"; done
say "ok: linux $(uname -m), curl, unzip, python3, systemd"
if [ "$(id -u)" != 0 ] && [ "$DRY" = 0 ]; then die "run as root (it writes $PREFIX and a systemd unit)"; fi

step "agent release"
LATEST=$(curl -fsSL https://api.github.com/repos/ersinkoc/phonebox/releases/latest) || die "cannot reach the GitHub API"
TAG=$(printf '%s' "$LATEST" | python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"])')
VER=${TAG#v}
case "$(uname -m)" in
  x86_64|amd64) ARCH=x64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) die "unsupported architecture $(uname -m)" ;;
esac
ZIP="PhoneBoxAgent-${VER}-linux-${ARCH}.zip"
BASE="https://github.com/ersinkoc/phonebox/releases/download/${TAG}"
SUM_FILE="SHA256SUMS-${VER}.txt"
say "release $TAG, asset $ZIP"

if [ "$SKIP_AGENT" = 0 ]; then
  run curl -fsSL -o "$TMP/$ZIP" "$BASE/$ZIP"
  run curl -fsSL -o "$TMP/$SUM_FILE" "$BASE/$SUM_FILE"
  if [ "$DRY" = 0 ]; then
    WANT=$(grep " $ZIP\$" "$TMP/$SUM_FILE" | awk '{print $1}')
    [ -n "$WANT" ] || die "no checksum for $ZIP in $SUM_FILE"
    GOT=$(sha256sum "$TMP/$ZIP" | awk '{print $1}')
    [ "$WANT" = "$GOT" ] || die "checksum mismatch for $ZIP"
    say "checksum verified"
    step "install agent to $PREFIX"
    run mkdir -p "$PREFIX"
    run unzip -oq "$TMP/$ZIP" -d "$TMP/extract"
    if [ -d "$TMP/extract/PhoneBoxAgent" ]; then
      run cp -a "$TMP/extract/PhoneBoxAgent/." "$PREFIX/"
    else
      run cp -a "$TMP/extract/." "$PREFIX/"
    fi
    run chmod +x "$PREFIX/PhoneBoxAgent"
    say "agent installed at $PREFIX/PhoneBoxAgent"
  fi
else
  say "--skip-agent: leaving the installed agent alone"
fi

step "systemd unit"
if [ "$DRY" = 0 ]; then
  cat >"$UNIT" <<EOF
[Unit]
Description=PhoneBox agent (desk panel host side)
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$PREFIX
Environment=HOME=/root
ExecStart=$PREFIX/PhoneBoxAgent
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
  run systemctl daemon-reload
  run systemctl enable --now phonebox.service
  for _ in $(seq 1 40); do
    curl -fsS "$AGENT_URL/api/settings" >/dev/null 2>&1 && break
    sleep 0.5
  done
  curl -fsS "$AGENT_URL/api/settings" >/dev/null || die "agent did not answer on $AGENT_URL (systemctl status phonebox)"
  say "agent is answering on $AGENT_URL"
fi

step "panel scripts and settings"
SRC=$(cd "$(dirname "$0")" && pwd)
run mkdir -p "$PANEL_DIR"
run cp -a "$SRC/scripts" "$SRC/actions" "$SRC/config" "$SRC/docs" "$PANEL_DIR/"
run chmod +x "$PANEL_DIR"/scripts/*.sh "$PANEL_DIR"/actions/*.sh 2>/dev/null || true
run ln -sf "$PANEL_DIR/scripts/notify.sh" /usr/local/bin/phonebox-notify
say "scripts in $PANEL_DIR, phonebox-notify on PATH"

if [ "$DRY" = 0 ]; then
  CFG="${HOME:-/root}/.config/PhoneBox/config.json"
  mkdir -p "$(dirname "$CFG")"
  if [ -f "$CFG" ]; then
    cp "$CFG" "$CFG.bak-$(date +%Y%m%d%H%M%S)"
    say "existing settings backed up"
  fi
  # Build settings through the agent's own API so schema normalisation is whatever the app wants;
  # the repo template supplies pages/rules/shortcuts and anything else the running agent lacks.
  curl -fsS "$AGENT_URL/api/settings" >"$TMP/live.json"
  python3 - "$TMP/live.json" "$SRC/config/config.template.json" "$TMP/put.json" "$CITY" "$HOURLY_12" <<'PY'
import json, sys
live_p, tpl_p, out_p, city, hour12 = sys.argv[1:6]
live = json.load(open(live_p))
tpl = json.load(open(tpl_p))
for key in ("pages", "rules", "shortcuts", "calendars"):
    live[key] = tpl.get(key, live.get(key))
live.setdefault("lan", {})["enabled"] = True
live.setdefault("display", {})["hour12"] = hour12 == "1"
if city:
    live.setdefault("weather", {})["city"] = city
json.dump(live, open(out_p, "w"))
print("settings prepared: pages=%d rules=%d shortcuts=%d lan.enabled=%s weather=%s"
      % (len(live.get("pages", [])), len(live.get("rules", [])), len(live.get("shortcuts", [])),
         live["lan"]["enabled"], (live.get("weather") or {}).get("city")))
PY
  curl -fsS -X PUT "$AGENT_URL/api/settings" -H 'Content-Type: application/json' -d @"$TMP/put.json" >/dev/null \
    || die "settings PUT rejected"
  curl -fsS "$AGENT_URL/api/settings" | python3 -c '
import json,sys
d=json.load(sys.stdin)
print("verified: pages=%d shortcuts=%d lan.enabled=%s hour12=%s"
      % (len(d.get("pages",[])), len(d.get("shortcuts",[])), d["lan"]["enabled"], d["display"]["hour12"]))
'
  TOKEN=$(python3 -c "import json;print(json.load(open('${HOME:-/root}/.config/PhoneBox/config.json'))['lan']['token'])" 2>/dev/null)
  if [ -n "${TOKEN:-}" ]; then
    phonebox-notify "Panel installed" "PhoneBox is running on $(hostname -s). Pair the phone next." || true
    say "test notification queued"
  fi
fi

step "firewall"
if command -v ufw >/dev/null; then
  run ufw allow in on tailscale0 to any port 8766 proto tcp
  run ufw allow from 100.64.0.0/10 to any port 8766 proto tcp
  say "ufw: allowed 8766 from the tailnet and on tailscale0 (harmless when unused)"
else
  say "no ufw found; make sure TCP 8766 is reachable from the phone"
fi

step "pairing"
if command -v python3 >/dev/null; then
  VENV=${PANEL_DIR}/.venv
  if [ "$DRY" = 0 ] && [ ! -x "$VENV/bin/python" ]; then
    python3 -m venv "$VENV" >/dev/null 2>&1 && "$VENV/bin/pip" -q install segno websocket-client >/dev/null 2>&1 \
      && say "python deps installed in $VENV" || say "could not create the venv; install segno and websocket-client yourself"
  fi
  PY=$VENV/bin/python; [ -x "$PY" ] || PY=python3
  if [ -n "$HOSTS" ]; then
    run "$PY" "$PANEL_DIR/scripts/pair.py" --hosts "$HOSTS" --out /tmp/phonebox-pair.png
    say "scan /tmp/phonebox-pair.png, or use the link printed above"
  else
    say "no --hosts given: run $PY $PANEL_DIR/scripts/pair.py --hosts <tailnet-ip> to mint the QR"
  fi
fi

step "done"
cat <<EOF
agent      systemctl status phonebox
dashboard  ssh -N -L 8765:127.0.0.1:8765 <host>   then http://127.0.0.1:8765/
notify     phonebox-notify "Title" "Body"
settings   curl -s $AGENT_URL/api/settings
next       open the PhoneBox app on the phone and scan the QR
EOF
