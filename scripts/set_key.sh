#!/usr/bin/env bash
# Put YOUR personal MAP API key on the board without it touching the repo, the shell history or the chat.
#   BOARD=10.221.33.93 SSH_OPTS="-i ~/.ssh/pineacam" ./scripts/set_key.sh
# Writes MAP_API_KEY to /root/tutor/tutor.env (chmod 600, used by the tool server and copied into the tutor profile by
# activate.sh as foreground.apiKey - docs/03: a non-empty foreground.apiKey is used before the QR binding).
# It does NOT edit the live /root/o5_config.json. Then run activate.sh again.
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
read -rsp "MAP personal API key (input hidden): " KEY; echo
[ -n "$KEY" ] || { echo "empty key"; exit 1; }
printf '%s' "$KEY" | ssh $SSH_OPTS "root@$BOARD" 'python3 -c "
import os, sys
key = sys.stdin.read().strip()
if not key:
    sys.exit(\"no key received on stdin - nothing written\")
env = \"/root/tutor/tutor.env\"
lines = [l for l in open(env).read().splitlines() if not l.startswith(\"MAP_API_KEY=\")] if os.path.exists(env) else []
os.umask(0o077)
open(env + \".tmp\", \"w\").write(\"\n\".join([\"MAP_API_KEY=\" + key] + lines) + \"\n\")
os.chmod(env + \".tmp\", 0o600); os.replace(env + \".tmp\", env)
print(\"key stored in %s (not printed); restarting tutor service\" % env)
" && systemctl restart tutor && sleep 2 && curl -s http://127.0.0.1:8792/health; echo'
