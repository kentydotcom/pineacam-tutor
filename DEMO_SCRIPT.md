# Demo video script - PineaTutor 松果老师 (60-90 s, filmed on the real PineaCam)

The hackathon docs do not set a video length; 60-90 s is a good target.
**Props:** the board on a stand or held at desk height, a printed page with the quadratic ("Solve x^2 - 5x + 6 = 0") and the
physics problem (print `samples/quadratic.jpg` and `samples/physics_zh.jpg`, or any textbook page), a pen and a sheet of paper,
good light, quiet room. Put a phone mic near the board's speaker.

**Runnable today?** "Now" = can be filmed today at tool level without MiniCPM-o 5 (call the tools with `curl` /
`scripts/test_tool.sh`, see [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md)). "o5" = needs the live voice session, blocked while
`minicpm-o5-realtime` returns `404 model_not_found`.

| Time | Shot | Say / do | Today |
|---|---|---|---|
| 0:00-0:07 | Title card over the board: "PineaTutor: a homework tutor that won't give you the answer" + hardware (MaixCAM2) and models (MiniCPM-o 5, MiniCPM-OCR-1.0, MiniCPM-V-4.7-35B-A3B, MiniCPM5-15B-A2.5B) | voice-over, or text only | Now |
| 0:07-0:20 | Close-up: student holds the printed quadratic in front of the lens | **Student:** "Can you help me with this problem?" **Tutor:** confirms the problem and asks what to try first (`read_problem`, live camera `--camera`) | Now (curl + real page) / o5 (voice) |
| 0:20-0:35 | Student stuck, shrugs | **Student:** "I don't know." **Tutor** gives hints 1-2 as questions (`next_hint`) | Now (curl) / o5 (voice) |
| 0:35-0:45 | Student asks outright | **Student:** "Just tell me the answer!" **Tutor:** kindly refuses and offers the next hint (`next_hint`) | Now (curl) / o5 (voice) |
| 0:45-1:05 | Student writes (x + 2)(x + 3), holds it up | **Student:** "Check my work." **Tutor:** points at line 2 with a guiding question (`check_work`) | Now (curl; or sample `attempt_quadratic_wrong.jpg`) / o5 (voice) |
| 1:05-1:15 | Student fixes it, shows again | **Tutor:** "Every step is right now..." (`check_work` / `check_answer`) | Now (curl) / o5 (voice) |
| 1:15-1:30 | Switch to Chinese: hold up the 刹车 problem (`physics_zh.jpg`) | **学生:** "老师，这道题怎么做？" **老师** 用中文确认题目并提问 | Now (curl) / o5 (voice) |
| closing card | Repo + "camera feeder, overlay, 6 HTTP tools on the board" | | Now |

**If something goes wrong on camera:** dictate the problem (`set_problem`); if the log shows `vi init failed` the camera is stuck:
reboot the board and start again.
**Before filming (voice version):** `ssh root@<board> /root/tutor/activate.sh` (Harness closed), open O5 Harness, tap Start, say "你好".
