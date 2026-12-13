# 🎓 PineaTutor 松果老师

![MIT](https://img.shields.io/badge/license-MIT-green) ![OpenBMB PineaCam Hackathon](https://img.shields.io/badge/OpenBMB-PineaCam%20Hackathon%2013%20Dec%202026-blue) ![Hardware](https://img.shields.io/badge/hardware-Sipeed%20MaixCAM2%20(AX630C)-orange) ![Models](https://img.shields.io/badge/models-MiniCPM--OCR%20%C2%B7%20MiniCPM--V%204.7%20%C2%B7%20MiniCPM5%20%C2%B7%20MiniCPM--o%205-purple) ![No keys](https://img.shields.io/badge/API%20keys%20in%20repo-none-brightgreen) ![Status](https://img.shields.io/badge/voice%20(o5)-blocked%20today%20(404)-red)

> **A homework tutor that won't give you the answer.**
> Hold a maths or physics problem up to the camera. PineaTutor reads it, solves it *privately*, and coaches you one question at a time.

![Architecture](docs/img/architecture.svg)

**Kent Lau (solo)** · OpenBMB / ModelBest **PineaCam 松果CAM** hackathon · Sun 13 Dec 2026 · MIT licence
🌐 Landing page: <https://pineacam-tutor-kl.fly.dev> (Fly.io; static page in [`site/`](site/), see [Deploy the landing page](#-landing-page-flyio)) · 🎬 Demo script: [DEMO_SCRIPT.md](DEMO_SCRIPT.md) · 🎥 Filming without o5: [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md)

**中文简介：** 松果老师是一个跑在 松果CAM（Sipeed MaixCAM2）上的"苏格拉底式"作业辅导员。学生把印刷或手写的数学/物理题举到摄像头前，摄像头拍高清照片，云端 MiniCPM-OCR + MiniCPM-V 读题并在后台私下解题，语音老师（MiniCPM-o 5）通过 6 个 HTTP 工具逐级给提示（话题 → 方法 → 列式 → 一步示范），**绝不直接给答案**；学生把解题过程写在纸上说"帮我检查"，老师会读出手写内容并指出**第一处错误**。支持普通话 / 粤语语音和简体中文文字。⚠️ 今天 `minicpm-o5-realtime` 对我们的 Key 返回 404，实时语音尚未端到端验证，工具层已在真机跑通（见 [限制](#-honest-limitations--诚实的限制)）。

---

## 📑 Contents

[Pitch](#-pitch) · [Problem & solution](#-problem--solution) · [Features](#-features) · [Architecture](#-architecture) · [Sequence](#-sequence-help-me-with-this-question) · [Tutoring flow](#-tutoring-flow-state-machine) · [Hardware](#-hardware) · [Models](#-models-exact-ids-from-the-code) · [Tools](#-the-six-tools) · [Deployment](#-deployment-topology) · [Run it](#-run-it) · [Status & o5 note](#-status-on-13-dec-2026--o5-access) · [Tests](#-what-was-tested) · [Limits](#-honest-limitations--诚实的限制) · [Credits](#-credits)

## 🎯 Pitch

Homework helpers on phones hand over the answer in one tap. Students copy it and learn nothing. PineaTutor lives on a small camera board on the desk: it **sees** the page, **hears** the student, and **only asks questions**. The full solution stays inside a tiny local service and is released one hint at a time.

| | |
|---|---|
| 🧠 One line | Socratic tutor on a small camera board |
| 👀 Sees | Printed or handwritten problem, formulas, diagrams (1280×960 snapshot) |
| 🗣️ Talks | English, 普通话, 粤语 voice; 简体中文 text on screen |
| 🪜 Teaches | 4-step hint ladder, then (only if asked) the answer |
| ✍️ Checks | Reads the student's handwriting, points at the **first wrong line** |

## 🧩 Problem & solution

| Problem | PineaTutor's answer |
|---|---|
| Answer-engines short-circuit learning | The voice agent only receives **one hint at a time**; the worked solution never leaves `tutor_server.py` |
| Typing a maths problem into a chat box is slow | The camera does it: OCR + vision model transcribe the page |
| Chat tutors cannot see the student's working | `tutor_check_work` photographs the paper and finds the first wrong line |
| A single model can be wrong | A second model (MiniCPM5-15B-A2.5B) cross-checks the solution in the background; disagreement makes the tutor cautious |
| Kids use a screen already | A small desk device with a touchscreen overlay and voice: no tablet, no tab-switching |

## ✨ Features

- 📷 **Read the page** - `tutor_read_problem` takes a full-resolution photo while the voice session keeps streaming low-res frames (own camera feeder, no fight over the sensor)
- 🪜 **Hint ladder** - topic question → method nudge → set-up → one worked step; the answer is released only with `reveal_answer=true` after hint 4
- ✍️ **Check my work** - handwriting transcribed line by line; equivalent forms and other valid methods are accepted
- 🧮 **Check an answer** - numeric match, else a model judge, without revealing the right value
- 🖥️ **Touchscreen overlay** - problem and current hint blended onto the 640×480 screen
- 🌏 **Bilingual** - the tutor answers in the student's language
- 🔐 **No secrets in the repo** - `.gitignore` blocks `*.env`, `o5_config*.json`, `*.key`; the personal MAP key lives only on the board (mode 600)

![Overlay mock-up](docs/img/overlay-mock.svg)

## 🏗️ Architecture

```mermaid
flowchart LR
  S(["🧑‍🎓 Student + page"]) -->|"show page / speak"| CAM
  subgraph BOARD ["PineaCam - Sipeed MaixCAM2 (AX630C)"]
    CAM["📷 Camera 1280x960"]
    MIC["🎤 Mic + 🔊 Speaker"]
    H["CPM / O5 Harness 1.1.7<br/>voice agent + function calling"]
    CF["camera feeder<br/>feeder_camera_snap.py"]
    DF["display feeder<br/>feeder_display_overlay.py"]
    T["tutor_server.py<br/>127.0.0.1:8792<br/>6 HTTP tools"]
    LCD["2.4in touchscreen"]
    CAM --> CF
    CF -->|"512x384 frames"| H
    MIC <--> H
    H -->|"HTTP tool calls"| T
    T -->|"snapshot hook"| CF
    T -->|"display.json"| DF --> LCD
  end
  subgraph MAP ["ModelBest MAP - api.modelbest.cn"]
    OCR["MiniCPM-OCR-1.0"]
    V["MiniCPM-V-4.7-35B-A3B"]
    R["MiniCPM5-15B-A2.5B"]
    O5["MiniCPM-o 5 realtime<br/>minicpm-o5-realtime"]
  end
  T -->|"page photo"| OCR
  T -->|"photo, handwriting, solve"| V
  T -->|"cross-check, fallback solver"| R
  H <-->|"realtime audio+video"| O5
  O5 -. "404 for our key on 13 Dec" .- H
```

**Why a custom camera feeder?** CPM Harness owns the camera while it runs. `board/feeder_camera_snap.py` (set via `device.cameraFeederPath`) opens the sensor at 1280×960, streams 512×384 frames to Harness as usual, and writes a full-resolution JPEG when a tool asks, so handwriting stays legible.

**Where does the solution live?** Only in `tutor_server.py` memory. The tool replies carry the hint text plus the "tutor rules" (1-2 short sentences, end with one question, never state the answer), so the realtime model cannot leak what it never received.

## 🔁 Sequence: "help me with this question"

```mermaid
sequenceDiagram
  actor St as Student
  participant H as CPM Harness (voice)
  participant T as tutor_server :8792
  participant C as Camera feeder
  participant M as MAP (OCR / V / MiniCPM5)
  St->>H: "Can you help me with this problem?"
  H->>T: POST /read_problem
  T->>C: snapshot hook
  C-->>T: 1280x960 JPEG
  par OCR and vision in parallel
    T->>M: MiniCPM-OCR-1.0 (page text)
    T->>M: MiniCPM-V-4.7-35B-A3B (problem JSON)
  end
  M-->>T: problem text, subject, language
  T-->>H: "PROBLEM LOADED" + rules (no answer)
  T->>T: show problem on screen
  T--)M: background: solve (MiniCPM-V) + cross-check (MiniCPM5)
  H-->>St: "What do you think the first step is?"
  St->>H: "I don't know."
  H->>T: POST /next_hint
  T-->>H: HINT 1 of 4 (topic question)
  H-->>St: guiding question
  St->>H: "Just tell me the answer!"
  H->>T: POST /next_hint
  T-->>H: HINT 2 of 4 (method nudge)
  H-->>St: kind refusal + next question
  St->>H: (writes an attempt) "Check my work"
  H->>T: POST /check_work
  T->>M: photo -> transcribe, compare with solution
  T-->>H: first wrong line + error type + guiding question
  H-->>St: "Look at line 2 again - what happens to the sign?"
```

## 🔄 Tutoring flow (state machine)

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Reading: tutor_read_problem / tutor_set_problem
  Reading --> ProblemLoaded: OCR + V ok
  Reading --> Idle: not a problem (validated, asks to retry)
  ProblemLoaded --> Hinting: student stuck
  Hinting --> Hinting: tutor_next_hint (1..3)
  Hinting --> WorkedStep: hint 4
  WorkedStep --> Revealed: reveal_answer=true
  ProblemLoaded --> Checking: tutor_check_work
  Hinting --> Checking: tutor_check_work
  Checking --> Hinting: first wrong line found
  Checking --> Solved: all lines correct
  Hinting --> Solved: tutor_check_answer correct
  Revealed --> Solved
  Solved --> Idle: new page
  Hinting --> Hinting: tutor_repeat
```

![Hint ladder](docs/img/hint-ladder.svg)

## 🔧 Hardware

| Part | Detail |
|---|---|
| Board | **PineaCam 松果CAM = Sipeed MaixCAM2**, SoC **AX630C** |
| Camera | On-board sensor, tool snapshots at 1280×960, 512×384 stream to Harness |
| Audio | 2 microphones + speaker (voice conversation through Harness) |
| Screen | 2.4" touchscreen, 640×480 composed overlay |
| Network | Wi-Fi 6 (a phone hotspot works); models run in the cloud |
| OS / software | Ubuntu 22.04, MaixPy 4.12.6, CPM/O5 Harness 1.1.7 (preinstalled) |
| Extras | none (a pen and paper) |

## 🧠 Models (exact IDs from the code)

All calls go through the ModelBest **MAP** API (`https://api.modelbest.cn`). Defaults are in `board/tutor_server.py` and can be overridden with env vars (`board/tutor.env.example`).

| Role | Model ID | Where in code |
|---|---|---|
| Live voice + vision "teacher" | `minicpm-o5-realtime` (MiniCPM-o 5; fallback `MiniCPM-o-4.5-Realtime`) | `scripts/configure_harness.py` `--realtime-model` |
| Page OCR | `MiniCPM-OCR-1.0` | `TUTOR_OCR_MODEL` |
| Handwriting, formulas, diagrams, structured JSON | `MiniCPM-V-4.7-35B-A3B` | `TUTOR_VLM_MODEL` |
| Private solver (~3 s) | `MiniCPM-V-4.7-35B-A3B`, fallback `MiniCPM5-15B-A2.5B` | `TUTOR_SOLVER_MODEL`, `TUTOR_SOLVER_FALLBACK` |
| Independent cross-check (background) | `MiniCPM5-15B-A2.5B` (thinking model, 15-30 s) | `TUTOR_VERIFY_MODEL` |
| Text-to-speech | **not used by this repo**: speech comes from the MiniCPM-o 5 realtime session. (VoxCPM2 is available on MAP for our key but is not wired in here.) | - |

## 🛠️ The six tools

CPM Harness calls these as custom HTTP tools on `127.0.0.1:8792` (definitions and persona in `board/harness_tools.json`).

| Tool | Endpoint | What it does |
|---|---|---|
| `tutor_read_problem` | `POST /read_problem` | Photo → OCR + MiniCPM-V → problem text, subject, language, diagram description; shows it on screen; solves privately in the background. Never returns the answer |
| `tutor_set_problem` | `POST /set_problem` | Same, from words the student dictated |
| `tutor_next_hint` | `POST /next_hint` | Hint ladder 1-4; answer only with `reveal_answer=true` after hint 4 |
| `tutor_check_work` | `POST /check_work` | Photo of handwriting → line-by-line transcript → **first wrong line**, error type, guiding question |
| `tutor_check_answer` | `POST /check_answer` | Spoken answer: numeric match, else a model judge; never reveals the value |
| `tutor_repeat` | `POST /repeat` | Repeat the problem and last hint, no new photo |

Sample pages the tools were tested on (generated by `tests/make_samples.py`; no people in any image):

<table>
<tr>
<td align="center" width="25%"><img src="docs/img/quadratic.jpg" alt="Printed quadratic problem"><br><b>Printed quadratic</b></td>
<td align="center" width="25%"><img src="docs/img/attempt_quadratic_wrong.jpg" alt="Attempt with a sign error"><br><b>Attempt with a sign error</b></td>
<td align="center" width="25%"><img src="docs/img/attempt_quadratic_right.jpg" alt="Corrected attempt"><br><b>Corrected attempt</b></td>
<td align="center" width="25%"><img src="docs/img/physics_zh.jpg" alt="Chinese physics braking problem"><br><b>中文物理题 (刹车)</b></td>
</tr>
</table>

## 🚀 Deployment topology

```mermaid
flowchart TB
  subgraph LAPTOP ["Developer laptop (T14, Kubuntu)"]
    D["scripts/deploy.sh<br/>activate.sh / restore.sh<br/>test_tool.sh"]
  end
  subgraph HOT ["Phone hotspot / Wi-Fi"]
    direction LR
    B["PineaCam 10.x.x.x<br/>sshd :22"]
  end
  subgraph BRD ["On the board"]
    SYS["systemd: tutor.service<br/>tutor_server.py :8792<br/>/root/tutor, /tmp/tutor"]
    HAR["CPM / O5 Harness<br/>/root/o5_config.json<br/>(swapped by activate.sh, backed up)"]
    ENV["/root/tutor/tutor.env<br/>MAP_API_KEY (mode 600)"]
  end
  CLOUD["ModelBest MAP<br/>api.modelbest.cn"]
  FLY["Fly.io: pineacam-tutor-kl<br/>static landing page (nginx)"]
  D -- "ssh/scp" --> B
  B --- SYS
  B --- HAR
  SYS --- ENV
  HAR -- "HTTP tools 127.0.0.1:8792" --> SYS
  SYS -- "HTTPS" --> CLOUD
  HAR -- "WebSocket" --> CLOUD
  FLY -. "links to repo and demo" .- D
```

The tool service has its own port (8792) and folders, so it coexists with other projects on the same board (`deploy.sh` never touches `/root/o5_config.json`).

## ▶️ Run it

**Prerequisites:** the board is on Wi-Fi and bound by QR (docs/01) **or** you have a personal MAP key; your computer can SSH to it (`ssh root@<board-ip>`, default password `sipeed`, ideally `ssh-copy-id` first).

```bash
export BOARD=<board-ip>  SSH_OPTS="-i ~/.ssh/<key> -o BatchMode=yes"

# 1. install the tool service on the board (port 8792). Does NOT touch /root/o5_config.json
./scripts/deploy.sh

# 2. (optional) your own MAP key, typed with hidden input, stored only on the board
./scripts/set_key.sh

# 3. test every tool from your computer with the generated sample pages (no camera, no voice)
./scripts/test_tool.sh            # add --camera to also take a real snapshot

# 4. make the tutor the board's voice agent (exit "O5 Harness" first), then start it on the board
ssh root@$BOARD /root/tutor/activate.sh
# undo:  ssh root@$BOARD /root/tutor/restore.sh
```

**Env file** (copy `board/tutor.env.example` to `/root/tutor/tutor.env` on the board, `chmod 600`, never commit it):

```ini
MAP_API_KEY=<your-personal-MAP-key-from-platform.modelbest.cn>   # placeholder - NOT a real key
TUTOR_ALLOW_DEVICE_BINDING=1        # fall back to the board's QR-binding credential if the key is empty
#TUTOR_SOLVER_MODEL=MiniCPM5-15B-A2.5B
#TUTOR_VLM_MODEL=MiniCPM-V-4.7-35B-A3B
#TUTOR_OCR_MODEL=MiniCPM-OCR-1.0
#TUTOR_PORT=8792
```

Tool-level demo without the voice model (this is what works today), from a shell on the board with a printed page under the lens:

```bash
curl -s -XPOST localhost:8792/read_problem -H 'Content-Type: application/json' -d '{}'
curl -s -XPOST localhost:8792/next_hint    -H 'Content-Type: application/json' -d '{}'
curl -s -XPOST localhost:8792/check_work   -H 'Content-Type: application/json' -d '{}'
```

Full shot list: [DEMO_SCRIPT.md](DEMO_SCRIPT.md). Filming at tool level today: [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md).

### 🔑 Keys

- Nothing secret is in this repo (`.gitignore` blocks `*.env`, `o5_config*.json`, `*.key`, `*.pem`).
- Default credential: the board's own QR-binding (what the preinstalled apps use). Better for your own programs: a personal MAP key stored by `scripts/set_key.sh` on the board only.

## 📡 Status on 13 Dec 2026 + o5 access

| Item | Status |
|---|---|
| Tool server, OCR + vision reading, hint ladder, check-my-work, bilingual hints | ✅ passed at tool level on the real PineaCam |
| Camera feeder + full-res snapshot | ✅ tested (≈25 fps pipe to a Harness-style consumer, ≈0.2 s snapshot latency) |
| Harness accepts the generated profile and launches the feeder | ✅ |
| Real homework page under the live camera, on video | ⏳ to be filmed |
| **Live voice with `minicpm-o5-realtime`** | ❌ **blocked: `404 model_not_found` for our key on 13 Dec 2026**; organisers notified; no code change needed once access is enabled |
| Fallback `activate.sh --o45` (MiniCPM-o-4.5-Realtime) | ❌ websocket opens (101) then the server closes it with a backend error |
| **Curl-driven fallback** | ✅ the six tools are called with `curl` / `scripts/test_tool.sh` against the real board and a real page; [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md) shows the shots |

## 🧪 What was tested

Dry run on a real PineaCam (MaixCAM2, Harness 1.1.7): reading the printed quadratic; hints 1 and 2; refusing to give the answer early; catching the sign error in the student's working; accepting the corrected answer (2 or 3); the Chinese braking problem with a Chinese hint. A sample run log is in [`tests/sample_run.txt`](tests/sample_run.txt). The overlay renderer was tested with synthetic frames.

## ⚠️ Honest limitations / 诚实的限制

- 🔇 **The realtime voice conversation has not been run end-to-end**: `minicpm-o5-realtime` returned 404 for our key today. The demo is therefore tool-level (curl) unless access is enabled. 实时语音今天未能端到端验证。
- 🖥️ The touchscreen overlay is verified with synthetic frames; inside a running Harness it still needs a live check.
- ✍️ Real handwriting under real lighting is still to be shown on video; sample pages are generated, not real student work.
- 🤖 The tutor can be wrong. A second model cross-checks, and a disagreement makes the agent cautious, but a teacher should confirm. It is a study aid, not an exam tool.
- 🌐 Photos are sent to the MAP API for OCR and vision. Nothing is kept on the board beyond the last snapshot in `/tmp/tutor` (cleared on reboot).
- 📄 Pure-text problems, diagrams and handwriting work best flat, well lit, 15-25 cm from the lens. Only one program can own the camera; `vi init failed` means the board needs a reboot.
- 📚 Maths and physics only; no curriculum tracking, no student profiles.

## 🌐 Landing page (Fly.io)

A single static page in [`site/`](site/) (nginx on Alpine, `fly.toml`: app `pineacam-tutor-kl`, shared-cpu-1x 256 MB, auto-stop). Deploy:

```bash
cd site && fly deploy            # first time: fly launch --copy-config --name pineacam-tutor-kl --no-deploy
```

Intended URL: <https://pineacam-tutor-kl.fly.dev>. Status note: the T14's Fly login had expired when this README was written, so the page is **ready to deploy but may not be live yet**.

## 🗂️ Repo layout

```
board/tutor_server.py             HTTP tools (stdlib only)
board/map_client.py               MAP API client (personal key or board binding)
board/feeder_camera_snap.py       Harness camera feeder with high-res snapshot hook
board/feeder_display_overlay.py   Harness display feeder: problem / hint panel
board/snap_once.py                camera capture when Harness is not running
board/harness_tools.json          persona (taskPrompt) + the six HTTP tool definitions
board/tutor.service, tutor.env.example
scripts/deploy.sh activate.sh restore.sh set_key.sh test_tool.sh configure_harness.py
tests/make_samples.py             generates the sample pages in samples/
docs/img/                         architecture, hint ladder, overlay mock-up, sample pages
site/                             landing page + Dockerfile + fly.toml
DEMO_SCRIPT.md  VIDEO_FALLBACK.md
```

## 🙏 Credits

- **Kent Lau** (solo) - design, code, testing on the real device.
- **OpenBMB / ModelBest** - 松果CAM hardware, CPM/O5 Harness, MiniCPM-o 5, MiniCPM-OCR, MiniCPM-V, MiniCPM5 and the MAP API.
- **Sipeed** - MaixCAM2 and MaixPy. **Fly.io** - hosting for the landing page.
- Hackathon docs: <https://github.com/TheNight-Watch/pineacam-docs>.

Copyright (c) 2026 Kent Lau. Licensed under the MIT licence - see [LICENSE](LICENSE).
