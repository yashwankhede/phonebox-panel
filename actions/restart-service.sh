#!/usr/bin/env bash
# Panel button: restart one systemd unit and report the result.
# Usage: restart-service.sh <unit>       (a fixed unit may be baked in via PHONEBOX_UNIT)
set -uo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
NOTIFY=${PHONEBOX_NOTIFY:-$HERE/../scripts/notify.sh}
UNIT=${1:-${PHONEBOX_UNIT:-phonebox}}

if systemctl restart "$UNIT"; then
  sleep 2
  state=$(systemctl is-active "$UNIT")
  "$NOTIFY" "$UNIT restarted" "state: $state"
else
  "$NOTIFY" "$UNIT restart failed" "check journalctl -u $UNIT"
fi
