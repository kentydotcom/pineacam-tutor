# PineaTutor 松果老师 - a Socratic homework tutor on 松果CAM (PineaCam)

A student holds a maths or physics problem (printed or handwritten) in front of the PineaCam and talks to the live voice agent.
The agent **never just gives the answer**. It reads the problem from the camera, privately solves it, and then coaches with a
**hint ladder** (topic question -> method nudge -> set-up -> one worked step). The student can write their attempt on paper and say
"check my work": the tutor reads the handwriting and points at the **first wrong line** with a guiding question. The transcribed
problem and the current hint are shown on the touchscreen. Works in English and Chinese (普通话 / 粤语 voice, 简体中文 text).

Submission for the OpenBMB 松果CAM hackathon: real-device demo video (see [DEMO_SCRIPT.md](DEMO_SCRIPT.md)) + this repo.
**No API keys are stored in this repo** (see [Keys](#keys)).

## Hardware

| | |
|---|---|
| Board | Sipeed **MaixCAM2** (松果CAM kit): AX630C SoC, camera, 2.4" touchscreen, 2 microphones, speaker, Wi-Fi 6 |
| Software on the board | Ubuntu 22.04, MaixPy 4.12.6, **CPM Harness / O5 Harness 1.1.7** (preinstalled) |
| Network | Wi-Fi (a phone hotspot works). Models run in the cloud, nothing heavy runs on the board |
| Extra hardware | none (a pen and paper) |

## Models (all through the ModelBest MAP API, `https://api.modelbest.cn`)

| Role | Model | Where |
|---|---|---|
| Live voice + vision conversation (the "teacher") | **MiniCPM-o 5** `minicpm-o5-realtime` (realtime, function calling) | foreground model of CPM Harness |
| Transcribe the printed / handwritten problem | **MiniCPM-OCR-1.0** (document OCR) + **MiniCPM-V-4.7-35B-A3B** (reads handwriting, formulas and diagrams, returns structured JSON) | `tutor_read_problem`, `tutor_check_work` |
| Solve privately + write the hint ladder | **MiniCPM-V-4.7-35B-A3B** (fast, ~3 s); fallback **MiniCPM5-15B-A2.5B** | `board/tutor_server.py` |
| Independent cross-check of the solution | **MiniCPM5-15B-A2.5B** (thinking model, background thread) - flags a disagreement so the tutor stays cautious | `board/tutor_server.py` |
| Compare the student's lines with the solution | MiniCPM-V-4.7-35B-A3B | `tutor_check_work`, `tutor_check_answer` |

Model IDs are configurable with environment variables (`board/tutor.env.example`). The realtime model ID is configurable too (see [Fallback realtime model](#fallback-realtime-model)).

## How it works

```
 student + page --> camera (1280x960 JPEG on request)         touchscreen overlay (problem / hint)
        |                       ^                                     ^
        v                       | snapshot hook                        | /tmp/tutor/display.json
 mic/speaker <--> CPM Harness (MiniCPM-o 5, realtime) --HTTP tools--> tutor_server.py (stdlib, 127.0.0.1:8792)
                                                                         |-- MAP: OCR, MiniCPM-V, text models
```

* CPM Harness owns the camera while it runs, so the repo ships its own **camera feeder** (`board/feeder_camera_snap.py`, set through
  `device.cameraFeederPath`). It opens the sensor at 1280x960, streams 512x384 frames to Harness as usual, and writes a
  full-resolution JPEG when a tool asks for one - so handwriting is legible without fighting Harness for the camera.
* A **display feeder** (`board/feeder_display_overlay.py`, `device.displayFeederPath`) blends a text panel with the problem / current hint onto
  the 640x480 screen Harness composes.
* `board/tutor_server.py` is a tiny standard-library HTTP service (systemd unit, port 8792) that Harness calls as custom HTTP tools.
  The worked solution stays inside this process; the voice agent only receives it one hint at a time.

### Tools the voice agent can call

| Tool | What it does |
|---|---|
| `tutor_read_problem` | Photo -> OCR + MiniCPM-V -> problem text, subject, language, diagram description. Shows it on screen, solves it privately in the background. Does **not** return the answer |
| `tutor_set_problem` | Same, from words the student dictated (when the camera cannot read it) |
| `tutor_next_hint` | Hint ladder: 1 topic question, 2 method nudge, 3 set-up, 4 one worked step. The full solution is only released with `reveal_answer=true` **after** hint 4 |
| `tutor_check_work` | Photo of the student's handwriting -> transcribed line by line -> finds the **first wrong line**, the error type and a guiding question (never the corrected line). Accepts equivalent forms and other valid methods |
| `tutor_check_answer` | Checks a spoken answer (numeric match, else a model judge) without revealing the right value |
| `tutor_repeat` | Repeats the current problem and last hint (no new photo) |

The persona / Socratic rules live in `board/harness_tools.json` (`taskPrompt`): speak the student's language, at most two short sentences,
end with one guiding question, never state the final answer.

## Run it

Prerequisites: the board is on Wi-Fi, bound by QR (docs/01) **or** you have a personal MAP key, and your computer can SSH to it
(`ssh root@<board-ip>`, default password `sipeed`, ideally `ssh-copy-id` first).

```bash
export BOARD=<board-ip>  SSH_OPTS="-i ~/.ssh/<key> -o BatchMode=yes"   # SSH_OPTS optional

# 1. install the tool service on the board (port 8792). Does NOT touch /root/o5_config.json
./scripts/deploy.sh

# 2. (optional) your own MAP key, typed with hidden input, stored only on the board in /root/tutor/tutor.env
./scripts/set_key.sh

# 3. test every tool from your computer with generated sample pages (no camera, no voice needed)
./scripts/test_tool.sh            # add --camera to also take a real snapshot

# 4. make the tutor the board's voice agent: first EXIT "O5 Harness" on the board's home screen, then
ssh root@$BOARD /root/tutor/activate.sh          # backs up the live config, swaps in the tutor profile
#    open "O5 Harness" on the board, tap Start (start in a quiet room; hold the page ~20 cm from the lens)

# undo (exit O5 Harness first): puts the previous config back
ssh root@$BOARD /root/tutor/restore.sh
```

`activate.sh` builds `/root/tutor/o5_config.tutor.json` from the official `config.example.json` (docs/03: never a partial file), keeps
`protocolVersion "5"` and `omniMode "video"`, adds the persona, six HTTP tools, the camera feeder and the display feeder, backs up the previous
live config under `/root/tutor/backups/`, and copies the profile to `/root/o5_config.json`. `restore.sh` reverses it.
The tool service uses its own port (8792) and its own folders (`/root/tutor`, `/tmp/tutor`), so it can live next to other projects on the same board.
Camera snapshots taken without Harness use `flock /tmp/pineacam-camera.lock` and write the busy marker, as docs/04 asks.

### Keys

* Nothing secret is in this repo (`.gitignore` blocks `*.env`, `o5_config.json`, `*.key`).
* Default: the board's own QR-binding credential (the same one the preinstalled apps use) - nothing to configure.
* Better for your own programs (docs/02): a personal MAP API key, stored by `scripts/set_key.sh` in `/root/tutor/tutor.env` (mode 600, on the board only).
  `activate.sh` copies it into the tutor profile as `foreground.apiKey`. `activate.sh --carry-key` instead keeps the key already in the live config.

### Fallback realtime model

If the board's binding has no access to `minicpm-o5-realtime` (the realtime session fails with `404 model_not_found`), the tutor can be pointed at
`MiniCPM-o-4.5-Realtime`: `/root/tutor/activate.sh --o45` (or `TUTOR_REALTIME_MODEL=<id> activate.sh`). This only changes the model ID in
`foreground.endpoint`; Harness is built for o5, so treat the fallback as best-effort and re-run `activate.sh` (no flag) once o5 access works.

## Repo layout

```
board/tutor_server.py             HTTP tools (stdlib only)
board/map_client.py               MAP API client (personal key or board binding)
board/feeder_camera_snap.py       Harness camera feeder with high-res snapshot hook
board/feeder_display_overlay.py   Harness display feeder: problem / hint panel on the touchscreen
board/snap_once.py                camera capture when Harness is not running
board/harness_tools.json          persona (taskPrompt) + the six HTTP tool definitions
board/tutor.service, tutor.env.example
scripts/deploy.sh  activate.sh  restore.sh  set_key.sh  test_tool.sh  configure_harness.py
tests/make_samples.py             generates the sample pages in samples/ (printed quadratic, physics, Chinese physics, a worked attempt with a sign error)
tests/feeder_consumer.py, tests/overlay_smoke.py   board-side dev tools
```

## What was tested

On a real PineaCam (MaixCAM2, Harness 1.1.7): the tool server over HTTP with generated sample pages (printed quadratic, English and Chinese
physics word problems, a handwritten-style attempt with a deliberate sign error, a correct attempt, a dictated problem); the camera feeder
(full-resolution snapshot while streaming frames to a Harness-style consumer, ~25 fps pipe, 0.2 s snapshot latency); Harness starting with
the generated profile (it accepts the config and launches the feeder); the overlay renderer. Needs a live session to verify end to end:
the realtime voice conversation itself (depends on MiniCPM-o 5 access for the board / key), the touchscreen overlay inside a running Harness
(the overlay's compositing was tested with synthetic frames; the launcher owns the screen until Harness starts) and real handwriting under real lighting.

## Current status (13 Dec 2026)

* Dry run on the real PineaCam: reading the quadratic, hints 1 and 2, refusing to give the answer early, catching the sign error in
  the student's working, accepting the corrected answer (2 or 3) and the Chinese braking problem with a Chinese hint all **passed**
  at tool level. The live camera worked after a camera reset; the frames showed the room, so reading a real homework page under the
  camera is still to be shown on video.
* Live **voice** conversation is **blocked today**: `minicpm-o5-realtime` returns `404 model_not_found` for this key / binding. The
  organisers have been notified. No code change is needed once o5 access is enabled.
* Fallback `/root/tutor/activate.sh --o45` (MiniCPM-o-4.5-Realtime): not a working voice fallback today; the o4.5 realtime session
  was closed by the server with a backend error on 13 Dec 2026.
* Until o5 works, a real-device demo can be filmed at tool level: see [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md).
* Sample pages in `samples/` are generated (`tests/make_samples.py`) and show no people.

## Team / author

Kent Lau (solo) - OpenBMB / ModelBest PineaCam (松果CAM) hackathon, 13 Dec 2026.

## Safety and limits

* The tutor can be wrong. The solution is cross-checked by a second model and a disagreement makes the agent cautious, but a teacher
  should confirm. It is a study aid, not an exam tool.
* Photos are sent to the MAP API for OCR / vision; nothing is stored on the board beyond the last snapshot in `/tmp/tutor` (cleared on reboot).
* Pure-text problems, diagrams and handwriting work best flat, well lit, 15-25 cm from the lens.

## Licence

MIT - see [LICENSE](LICENSE).
