#!/usr/bin/env bash
# Run ON THE BOARD (ssh root@<board> /root/tutor/activate.sh) AFTER exiting O5 Harness on the home screen.
# Makes the Socratic tutor the board's active voice agent: backs up the live /root/o5_config.json, builds the tutor profile
# and swaps it in. Undo with /root/tutor/restore.sh.
#   activate.sh                       tutor on MiniCPM-o 5 (minicpm-o5-realtime)
#   activate.sh --o45                 tutor on the MiniCPM-o-4.5-Realtime fallback model (best effort, see README)
#   activate.sh --carry-key           keep the personal MAP key found in the live config (e.g. from another project's set_key)
#   (any other flag is passed to configure_harness.py)
set -eo pipefail
D=/root/tutor; BK=$D/backups; LIVE=${TUTOR_LIVE_CONFIG:-/root/o5_config.json}
if pgrep -f o5-harness-rs >/dev/null; then echo "O5 Harness is running - exit it on the board's home screen first (docs/03), then re-run."; exit 1; fi
mkdir -p "$BK" && chmod 700 "$BK"
EXTRA=""
for a in "$@"; do case "$a" in --o45) EXTRA="$EXTRA --realtime-model MiniCPM-o-4.5-Realtime";; *) EXTRA="$EXTRA $a";; esac; done
python3 $D/configure_harness.py $EXTRA
if [ -f $D/ACTIVE ]; then
  echo "tutor profile was already active - keeping the original backup $(cat $D/BACKUP_PATH 2>/dev/null)"
else
  B="$BK/o5_config.before-tutor-$(date +%Y%m%d-%H%M%S).json"
  if [ -f $LIVE ]; then cp -p $LIVE "$B"; chmod 600 "$B"; echo "$B" > $D/BACKUP_PATH; else echo NONE > $D/BACKUP_PATH; fi
  echo "backed up live config -> $(cat $D/BACKUP_PATH)"
fi
cp $D/o5_config.tutor.json $LIVE && chmod 600 $LIVE
date +%s > $D/ACTIVE
systemctl is-active --quiet tutor.service || systemctl restart tutor.service
echo "TUTOR ACTIVE. Open O5 Harness on the home screen and tap Start. Undo: /root/tutor/restore.sh"
