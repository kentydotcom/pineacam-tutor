#!/usr/bin/env bash
# Run on your computer (same Wi-Fi as the board):  BOARD=10.221.33.93 SSH_OPTS="-i ~/.ssh/pineacam" ./scripts/deploy.sh
# Installs the tutor tool server (port 8792, systemd) under /root/tutor. It does NOT touch /root/o5_config.json -
# use scripts/activate.sh for that.
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
SSH="ssh $SSH_OPTS root@$BOARD"
cd "$(dirname "$0")/.."
$SSH 'mkdir -p /root/tutor /tmp/tutor && chmod 700 /root/tutor'
scp $SSH_OPTS board/*.py board/harness_tools.json board/tutor.service board/tutor.env.example scripts/configure_harness.py \
    scripts/activate.sh scripts/restore.sh "root@$BOARD:/root/tutor/"
$SSH 'cd /root/tutor && chmod +x *.py *.sh && { [ -f tutor.env ] || { cp tutor.env.example tutor.env; chmod 600 tutor.env; }; }
cp tutor.service /etc/systemd/system/tutor.service && systemctl daemon-reload && systemctl enable tutor.service && systemctl restart tutor.service
sleep 2; curl -s http://127.0.0.1:8792/health; echo'
echo "Deployed. To make the tutor the board's voice agent: exit O5 Harness, then  $SSH /root/tutor/activate.sh"
