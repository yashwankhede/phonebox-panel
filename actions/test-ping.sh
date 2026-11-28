#!/usr/bin/env bash
# Panel button: prove the action key path end to end. If a notification shows up on the
# panel, a tap on the phone really ran a script on the host.
set -uo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
NOTIFY=${PHONEBOX_NOTIFY:-$HERE/../scripts/notify.sh}

"$NOTIFY" "Panel button works" "A shortcut on the panel ran a script on the host at $(date '+%H:%M:%S')"
