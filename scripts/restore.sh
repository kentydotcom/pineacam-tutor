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
rm -f $D/ACTIVE $D/BACKUP_PATH
echo "Tutor deactivated (the tutor tool service on :8792 keeps running; it is tiny and harmless)."
