#!/usr/bin/env bash
# Panel button: report host health as a notification.
# Set PHONEBOX_SERVICES to the systemd units you actually run.
set -uo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
NOTIFY=${PHONEBOX_NOTIFY:-$HERE/../scripts/notify.sh}
SERVICES=${PHONEBOX_SERVICES:-"phonebox"}

disk=$(df -h / | tail -1 | awk '{print $4 " free (" $5 " used)"}')
mem=$(free -g | awk '/^Mem:/{print $3 "G/" $2 "G"}')
load=$(cut -d' ' -f1-3 /proc/loadavg)
svc_bad=$(systemctl is-active $SERVICES 2>/dev/null | grep -c -v '^active$' || true)

"$NOTIFY" "Server health" "disk $disk | ram $mem | load $load | services down: $svc_bad"
