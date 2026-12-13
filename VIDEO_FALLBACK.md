# Filming a real-device demo today, without MiniCPM-o 5

The live voice conversation needs `minicpm-o5-realtime`, which currently returns `404 model_not_found` for this key; the organisers
have been notified. The six tutor tools, OCR / vision reading and the live camera capture run on the real PineaCam today. Film the
**real board** with a real printed page in front of the lens; no simulator footage.

## Setup
1. `export BOARD=<board-ip> SSH_OPTS="-i ~/.ssh/pineacam"` then `./scripts/deploy.sh` (does not change the Harness config).
2. Print `samples/quadratic.jpg`, `samples/attempt_quadratic_wrong.jpg`, `samples/attempt_quadratic_right.jpg`, `samples/physics_zh.jpg`
   (or write the attempt by hand).
3. Only one program can open the camera; close other apps on the board. If a capture says `vi init failed`, reboot.
4. Laptop beside the board with a large-font terminal; phone films board + page + laptop.

## Shot flow (matches DEMO_SCRIPT.md), real page under the camera
```bash
ssh -i ~/.ssh/pineacam root@$BOARD
# hold the printed quadratic in front of the lens:
curl -s -XPOST localhost:8792/read_problem -H 'Content-Type: application/json' -d '{}'
curl -s -XPOST localhost:8792/next_hint   -H 'Content-Type: application/json' -d '{}'    # hint 1
curl -s -XPOST localhost:8792/next_hint   -H 'Content-Type: application/json' -d '{}'    # hint 2 ("just tell me the answer" -> still a hint)
# hold up the attempt with the sign error:
curl -s -XPOST localhost:8792/check_work  -H 'Content-Type: application/json' -d '{}'
# hold up the corrected attempt:
curl -s -XPOST localhost:8792/check_work  -H 'Content-Type: application/json' -d '{}'
curl -s -XPOST localhost:8792/check_answer -H 'Content-Type: application/json' -d '{"answer":"two and three"}'
# hold up the Chinese physics page:
curl -s -XPOST localhost:8792/read_problem -H 'Content-Type: application/json' -d '{}'
curl -s -XPOST localhost:8792/next_hint   -H 'Content-Type: application/json' -d '{}'
cat /tmp/tutor/display.json     # the problem / hint text the touchscreen panel would show
```
If the live page is not read well, run `BOARD=$BOARD ./scripts/test_tool.sh` from the laptop, which uses the generated sample pages.

## Voice and on-screen panel
- **Speaker:** the tool server returns text; speech comes from MiniCPM-o 5 in Harness. Add a voice-over in editing (student
  questions and tutor replies, based on the tool output), in English and Chinese for the last shot.
- **Panel:** the problem / hint panel is drawn by the display feeder only while Harness runs. Show `cat /tmp/tutor/display.json`
  on the laptop, or cut in a rendered panel, captioned "touchscreen panel".
- **Caption suggestion:** "Voice uses MiniCPM-o 5 via CPM Harness; shown at tool level because o5 access is pending."

## When o5 access is enabled
`ssh root@$BOARD /root/tutor/activate.sh`, open O5 Harness, follow DEMO_SCRIPT.md with real speech; afterwards
`ssh root@$BOARD /root/tutor/restore.sh`.
