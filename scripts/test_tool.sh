#!/usr/bin/env bash
# Exercise every tool endpoint on the board from your computer, using the generated sample pages.
#   BOARD=10.221.33.93 SSH_OPTS="-i ~/.ssh/pineacam" ./scripts/test_tool.sh [--camera]
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
cd "$(dirname "$0")/.."
SSH="ssh $SSH_OPTS root@$BOARD"
post() { $SSH "curl -s -X POST http://127.0.0.1:8792/$1 -H 'Content-Type: application/json' -d '$2'"; echo; echo; }
[ -d samples ] || python3 tests/make_samples.py
$SSH 'mkdir -p /tmp/tutor'; scp $SSH_OPTS samples/*.jpg "root@$BOARD:/tmp/tutor/"
echo "== health"; $SSH 'curl -s http://127.0.0.1:8792/health'; echo
echo "== read_problem (printed quadratic)"; post read_problem '{"debug_image_path":"/tmp/tutor/quadratic.jpg"}'
echo "== next_hint x4"; for i in 1 2 3 4; do post next_hint '{}'; done
echo "== check_answer (wrong, then right)"; post check_answer '{"answer":"x = -2 and x = -3"}'; post check_answer '{"answer":"two and three"}'
echo "== check_work (deliberate sign error)"; post check_work '{"debug_image_path":"/tmp/tutor/attempt_quadratic_wrong.jpg"}'
echo "== check_work (correct attempt)"; post check_work '{"debug_image_path":"/tmp/tutor/attempt_quadratic_right.jpg"}'
echo "== physics word problem"; post read_problem '{"debug_image_path":"/tmp/tutor/physics.jpg"}'; post next_hint '{}'
echo "== Chinese physics problem"; post read_problem '{"debug_image_path":"/tmp/tutor/physics_zh.jpg"}'; post next_hint '{}'
echo "== dictated problem"; post set_problem '{"problem_text":"Solve 3x + 5 = 20 for x."}'; post repeat '{}'
if [ "$1" = "--camera" ]; then echo "== real camera"; post read_problem '{}'; fi
