#!/usr/bin/env bash
# Panel button: summarise scheduled job health (Hermes cron store) and push it to the panel.
# Point PHONEBOX_JOBS at another jobs.json if you schedule work some other way.
set -uo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
NOTIFY=${PHONEBOX_NOTIFY:-$HERE/../scripts/notify.sh}
JOBS=${PHONEBOX_JOBS:-$HOME/.hermes/cron/jobs.json}

msg=$(JOBS="$JOBS" python3 - <<'PY'
import json, os
path = os.environ["JOBS"]
try:
    jobs = json.load(open(path))["jobs"]
except Exception as e:
    print(f"cannot read {path}: {e}")
    raise SystemExit(0)
bad = [j["name"] for j in jobs if j.get("enabled") and j.get("last_status") == "error"]
if not bad:
    print(f"all {len(jobs)} scheduled jobs healthy")
else:
    print(f"{len(bad)} failing: " + ", ".join(bad[:4]) + (" …" if len(bad) > 4 else ""))
PY
)

"$NOTIFY" "Cron status" "$msg"
echo "$msg"
