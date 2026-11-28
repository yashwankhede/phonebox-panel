#!/usr/bin/env bash
# Push a notification to a PhoneBox desk panel.
# Usage: phonebox-notify "Title" "Body"
#        echo "Body" | phonebox-notify "Title"
set -euo pipefail

CFG=${PHONEBOX_CONFIG:-/root/.config/PhoneBox/config.json}
AGENT=${PHONEBOX_AGENT:-http://127.0.0.1:8765}
TITLE="${1:-Panel}"
BODY="${2:-}"

if [ -z "$BODY" ]; then
  BODY=$(cat)
fi

python3 - "$CFG" "$AGENT" "$TITLE" "$BODY" <<'PY'
import json, sys, urllib.request
cfg, agent, title, body = sys.argv[1:5]
token = json.load(open(cfg))["lan"]["token"]
req = urllib.request.Request(
    f"{agent}/api/notify",
    data=json.dumps({"title": title, "body": body}).encode(),
    method="POST",
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
)
print(urllib.request.urlopen(req, timeout=10).status)
PY
