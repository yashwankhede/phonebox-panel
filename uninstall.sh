#!/usr/bin/env bash
# Remove everything install.sh added. Settings are left in place unless --purge-settings is given.
#
#   ./uninstall.sh --yes
#   ./uninstall.sh --yes --purge-settings     also deletes ~/.config/PhoneBox
set -uo pipefail

PREFIX=/opt/phonebox
PANEL_DIR=/opt/phonebox-panel
UNIT=/etc/systemd/system/phonebox.service
PURGE=0
ASSUME_YES=0
DRY=0

while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX=${2:-}; shift 2 ;;
    --panel-dir) PANEL_DIR=${2:-}; shift 2 ;;
    --purge-settings) PURGE=1; shift ;;
    --yes|-y) ASSUME_YES=1; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) sed -n '2,6p' "$0"; exit 0 ;;
    *) printf 'unknown option %s\n' "$1" >&2; exit 1 ;;
  esac
done

run() { if [ "$DRY" = 1 ]; then printf '[dry-run] %s\n' "$*"; else "$@"; fi; }

if [ "$ASSUME_YES" = 0 ] && [ "$DRY" = 0 ]; then
  printf 'Remove the PhoneBox agent and panel scripts from this host? [y/N] '
  read -r a
  case "$a" in y|Y) ;; *) printf 'aborted\n'; exit 1 ;; esac
fi

run systemctl disable --now phonebox.service
run rm -f "$UNIT"
run systemctl daemon-reload

# the optional IPv6 forwarder, if it was installed
run systemctl disable --now phonebox-v6.service 2>/dev/null || true
run rm -f /etc/systemd/system/phonebox-v6.service

run rm -rf "$PANEL_DIR"
run rm -f /usr/local/bin/phonebox-notify
run rm -rf "$PREFIX"

if [ "$PURGE" = 1 ]; then
  run rm -rf "${HOME:-/root}/.config/PhoneBox"
  printf 'settings deleted\n'
else
  printf 'settings kept at %s/.config/PhoneBox (use --purge-settings to delete)\n' "${HOME:-/root}"
fi

printf 'done. firewall rules for 8766 were left alone; remove them with: ufw delete allow 8766/tcp\n'
