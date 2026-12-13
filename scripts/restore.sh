#!/usr/bin/env bash
# Run ON THE BOARD after exiting O5 Harness: puts back the config that was live before activate.sh.
set -eo pipefail
D=/root/tutor; LIVE=${TUTOR_LIVE_CONFIG:-/root/o5_config.json}
if pgrep -f o5-harness-rs >/dev/null; then echo "O5 Harness is running - exit it first."; exit 1; fi
[ -f $D/BACKUP_PATH ] || { echo "nothing to restore (tutor was never activated)"; exit 0; }
B=$(cat $D/BACKUP_PATH)
if [ "$B" = NONE ]; then rm -f $LIVE; echo "there was no config before the tutor: removed $LIVE (Harness falls back to defaults)"
elif [ -f "$B" ]; then cp -p "$B" $LIVE && chmod 600 $LIVE && echo "restored $B -> $LIVE"
else echo "backup $B is missing"; exit 1; fi
# Keep the personal MAP key: if the restored config has an empty foreground.apiKey, fill it from the board env files.
if [ -f $LIVE ]; then
python3 - "$LIVE" <<'PY'
import json, os, sys
path = sys.argv[1]
envs = ["/root/medlabel/medlabel.env", "/root/gpioagent/gpioagent.env", "/root/seeingeye/seeingeye.env", "/root/tutor/tutor.env"]
def board_key():
    for env in envs:
        try:
            for line in open(env, encoding="utf-8"):
                if line.startswith("MAP_API_KEY="):
                    k = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if k:
                        return k
        except OSError:
            pass
    return ""
try:
    c = json.load(open(path, encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(0)
fg = c.setdefault("foreground", {})
k = "" if fg.get("apiKey") else board_key()
if k:
    fg["apiKey"] = k
    old = os.umask(0o077)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=2)
    os.umask(old); os.chmod(path + ".tmp", 0o600); os.replace(path + ".tmp", path)
    print("carried the personal MAP key from the board env files into foreground.apiKey")
PY
fi
rm -f $D/ACTIVE $D/BACKUP_PATH
echo "Tutor deactivated (the tutor tool service on :8792 keeps running; it is tiny and harmless)."
