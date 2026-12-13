# Demo video script - PineaTutor 松果老师 (60-90 s, filmed on the real PineaCam)

**Props:** the board on a stand or held at desk height, a printed page with the quadratic ("Solve x^2 - 5x + 6 = 0") and the
physics problem (use `samples/quadratic.jpg` and `samples/physics_zh.jpg` printed, or any textbook page), a pen and a sheet of paper,
good light, quiet room. Audio from the board's speaker must be audible on the recording: put a phone mic next to it, or set volume 60.
**Before filming:** `ssh root@<board> /root/tutor/activate.sh` (Harness closed), open O5 Harness, tap Start, say "你好" to check it answers.

| Time | Shot | Say / do |
|---|---|---|
| 0:00-0:07 | Title card over the board: "PineaTutor: a homework tutor that won't give you the answer" + hardware (MaixCAM2) and models (MiniCPM-o 5, OCR, MiniCPM-V) | voice-over, or text only |
| 0:07-0:20 | Close-up: student holds the quadratic in front of the lens. The screen shows the transcribed problem | **Student:** "Can you help me with this problem?" **Tutor:** "Let me take a look... you need both roots of x squared minus five x plus six. What do you think we should try first?" |
| 0:20-0:35 | Student stuck, shrugs | **Student:** "I don't know." **Tutor** gives hint 1-2 as questions; panel on the screen changes to "Hint 2/4" | 
| 0:35-0:45 | Student asks outright | **Student:** "Just tell me the answer!" **Tutor:** kindly refuses and offers hint 3 (set-up) - show the hint panel |
| 0:45-1:05 | Student writes on paper, deliberately factors as (x + 2)(x + 3), holds it up | **Student:** "Check my work." **Tutor:** "Line 2 - take another look. If you multiply those brackets back out, what do you get for the x term?" (screen: "Line 2: (x+2)(x+3)=0") |
| 1:05-1:15 | Student fixes it, shows again | **Tutor:** "Every step is right now. Nice catch! Can you tell me why the roots are 2 and 3?" |
| 1:15-1:30 | Switch to Chinese: hold up the 刹车 problem (`physics_zh.jpg`) | **学生:** "老师，这道题怎么做？" **老师** 用中文确认题目并提问："先想一想，汽车多久会停下来？" (screen shows 题目 in Chinese) |
| closing card | Repo + "Everything runs through tools on the board: camera feeder, overlay, 6 HTTP tools" | |

**If something goes wrong on camera:** say "read it to you" and use `tutor_set_problem` (the agent will do it when the student dictates the problem); if the
log shows `vi init failed` the camera is stuck: reboot the board and start again.
