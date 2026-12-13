#!/usr/bin/env python3
"""PineaCam Socratic Homework Tutor - CPM Harness HTTP custom tools (stdlib only, 127.0.0.1:8792).

POST /read_problem    {"question": "..."}                -> camera snapshot -> OCR + MiniCPM-V -> problem text;
                                                           the problem is solved PRIVATELY in the background
POST /set_problem     {"problem_text": "..."}            -> same, from dictated / typed text (no camera)
POST /next_hint       {"student_message": "...", "reveal_answer": false}
                                                         -> next rung of the hint ladder 1 -> 2 -> 3 -> 4 (worked step)
POST /check_work      {"note": "..."}                    -> snapshot of the student's written attempt; finds the FIRST wrong step
POST /check_answer    {"answer": "..."}                  -> is the answer the student said out loud right? (no solution leaked)
POST /repeat          {}                                 -> current problem + last hint again (no new photo)
GET  /health

Harness POSTs the model-generated JSON arguments and feeds the response body back to MiniCPM-o 5.
The worked solution never leaves this process except through the hint ladder (see next_hint).
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def load_env(path):
    try:
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except OSError:
        pass


load_env(os.environ.get("TUTOR_ENV", os.path.join(HERE, "tutor.env")))

import map_client  # noqa: E402

PORT = int(os.environ.get("TUTOR_PORT", "8792"))
SNAP_DIR = os.environ.get("TUTOR_SNAP_DIR", "/tmp/tutor")
OCR_MODEL = os.environ.get("TUTOR_OCR_MODEL", "MiniCPM-OCR-1.0")
VLM_MODEL = os.environ.get("TUTOR_VLM_MODEL", "MiniCPM-V-4.7-35B-A3B")
SOLVER_MODEL = os.environ.get("TUTOR_SOLVER_MODEL", "MiniCPM-V-4.7-35B-A3B")   # ~3 s per solve
SOLVER_FALLBACK = os.environ.get("TUTOR_SOLVER_FALLBACK", "MiniCPM5-15B-A2.5B")  # thinking model, 15-30 s
VERIFY_MODEL = os.environ.get("TUTOR_VERIFY_MODEL", "MiniCPM5-15B-A2.5B")  # independent cross-check in the background
USE_VERIFY = os.environ.get("TUTOR_VERIFY", "1") == "1"
USE_OCR = os.environ.get("TUTOR_USE_OCR", "1") == "1"
DISPLAY_FILE = os.path.join(SNAP_DIR, "display.json")
CAMERA_LOCK = os.environ.get("TUTOR_CAMERA_LOCK", "/tmp/pineacam-camera.lock")
DEBUG = os.environ.get("TUTOR_DEBUG", "0") == "1"
MAX_LEVEL = 4

LOCK = threading.RLock()
S = {"id": 0, "problem": None, "subject": "", "lang": "en", "diagram": "", "sol": None, "state": "idle",
     "error": None, "verified": None, "level": 0, "last": "", "done": threading.Event(), "attempts": 0, "wrong_checks": 0}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- helpers
def is_cjk(text):
    n = len(re.findall(r"[\u4e00-\u9fff]", text or ""))
    return n >= 4 or (n > 0 and n * 4 >= len(re.sub(r"\s", "", text or "")))


def parse_json(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        return json.loads(t[i:j + 1])
    except ValueError:
        try:  # models sometimes emit raw newlines / stray backslashes inside strings
            return json.loads(re.sub(r"\\(?![\"\\/bfnrtu])", "", t[i:j + 1]), strict=False)
        except ValueError:
            return None


def clean_text(t):
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t or "")      # markdown image placeholders from OCR
    return re.sub(r"\s+\n", "\n", t).strip()


def substance(t):
    return len(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]", t or ""))


def caller_holds_lock():
    """True if a test wrapper holds the shared camera lock and told us so via /tmp/tutor/lock_held (containing its PID)."""
    if os.environ.get("TUTOR_LOCK_HELD") == "1":
        return True
    try:
        pid = int(open(os.path.join(SNAP_DIR, "lock_held")).read().strip())
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def harness_running():
    return subprocess.run(["pgrep", "-f", "o5-harness-rs"], stdout=subprocess.DEVNULL).returncode == 0


def our_feeder_running():
    return subprocess.run(["pgrep", "-f", os.path.join(HERE, "feeder_camera_snap.py")],
                          stdout=subprocess.DEVNULL).returncode == 0


def set_display(mode, title, body, level=0):
    """Write what the touchscreen overlay (feeder_display_overlay.py) should show."""
    try:
        os.makedirs(SNAP_DIR, exist_ok=True)
        tmp = DISPLAY_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"mode": mode, "title": title, "body": body, "level": level, "t": time.time()}, f, ensure_ascii=False)
        os.replace(tmp, DISPLAY_FILE)
    except OSError as e:
        log("display write failed", e)


def grab_jpeg(timeout=5.0):
    """High-res JPEG of what the camera sees right now."""
    os.makedirs(SNAP_DIR, exist_ok=True)
    req, out = os.path.join(SNAP_DIR, "snap.req"), os.path.join(SNAP_DIR, "snap.jpg")
    if our_feeder_running() or harness_running():
        if not our_feeder_running():
            raise RuntimeError("the Harness is running with a different project's camera feeder - activate the tutor profile "
                               "(scripts/activate.sh) and restart O5 Harness")
        t0 = time.time()
        with open(req, "w") as f:
            f.write(str(t0))
        while time.time() - t0 < timeout:
            if not os.path.exists(req) and os.path.exists(out) and os.path.getmtime(out) >= t0 - 0.05:
                return open(out, "rb").read(), "harness_feeder"
            time.sleep(0.05)
        try:
            os.remove(req)
        except OSError:
            pass
        raise RuntimeError("camera snapshot timed out")
    # Harness not running: take the camera ourselves, politely, under the shared board-wide camera lock.
    # Standalone capture takes the shared board-wide camera lock. Exception: a test wrapper that ALREADY holds it (and calls us
    # while holding it) sets TUTOR_LOCK_HELD=1, otherwise our own flock would wait on the wrapper's lock until timeout.
    lock_cmd = [] if caller_holds_lock() else ["flock", "-w", "20", CAMERA_LOCK]
    r = subprocess.run(lock_cmd + [sys.executable, os.path.join(HERE, "snap_once.py"), out],
                       capture_output=True, text=True, timeout=45,
                       env=dict(os.environ, LD_LIBRARY_PATH="/usr/local/lib:/usr/lib:/opt/lib:/opt/usr/lib:/soc/lib"))
    if r.returncode != 0:
        raise RuntimeError("standalone capture failed: " + (r.stderr or r.stdout)[-300:])
    return open(out, "rb").read(), "standalone"


def get_image(args):
    p = args.get("debug_image_path")
    if p:  # test hook for the sample images (only below our own folders)
        p = os.path.realpath(p)
        if not (p.startswith("/tmp/tutor/") or p.startswith("/root/tutor/")):
            raise RuntimeError("debug_image_path must be under /tmp/tutor or /root/tutor")
        return open(p, "rb").read(), "file"
    return grab_jpeg()


# ---------------------------------------------------------------- model prompts
OCR_PROMPT = "请识别并输出图片中的所有文字，保持原有排版。"

READ_PROMPT = """You are looking at a camera photo of a student's homework page (maths or physics), printed or handwritten.
Return ONLY one JSON object with keys:
"problem_text": the problem exactly as written, in its original language, with every number, unit, symbol and formula, in PLAIN TEXT
   (use ^ for powers, sqrt() for roots, / for fractions, no LaTeX). If several problems are visible, use the most prominent / top-left one.
   Do NOT include the student's own working or answer.
"subject": "math" | "physics" | "chemistry" | "other",
"language": "en" | "zh" | "other",
"diagram": a short description of any figure or diagram (labelled lengths, angles, forces, circuit parts) or "",
"student_work_present": true if handwritten working/answer by the student is visible below or beside the problem,
"is_problem": true only if a readable maths / physics / science problem is visible; false for a room, objects, people, a blank or unreadable page,
"legible": true/false (false if the page is blurry or cut off),
"confidence": "high" | "medium" | "low".
Never invent text you cannot read."""

SOLVE_PROMPT = """You are a careful maths and physics teacher preparing to tutor a student SOCRATICALLY. First solve the problem correctly
(re-check the arithmetic and units). Then write a hint ladder for the tutor to use, written in {lang_name}.
Return ONLY one JSON object (plain text maths, no LaTeX, no backslashes) with keys:
"final_answer": the final answer(s) with units,
"steps": a list of {{"n": 1, "what": "what this step does", "work": "the equation / computation", "result": "value or expression"}},
"concept": the key idea or formula needed, in <= 15 words,
"common_mistakes": a list of up to 3 typical student errors for this problem,
"hints": {{
  "1": a QUESTION that makes the student identify what is given, what is asked and which topic applies (no formulas, no numbers worked out),
  "2": a nudge to the right method or formula or principle (name it, do not apply it),
  "3": the set-up: tell how to write the first equation or draw the first diagram, with the unknown still unsolved, ending with a question,
  "4": ONE concrete worked step (the first real calculation, fully worked) but STOP before the final answer; never state the final answer
}}.
Each hint is at most 2 short sentences. Never put the final answer in hints 1-3.

PROBLEM ({subject}):
{problem}
{diagram}"""

CHECK_READ_PROMPT = """This is a camera photo of a student's handwritten working for a maths/physics problem.
Transcribe ONLY the student's own working line by line, exactly as written, INCLUDING any mistakes - do not fix or complete anything.
(If the printed problem is also on the page, ignore it.) Return ONLY one JSON object:
{"lines": ["line 1 as written", "line 2 ..."], "final_answer": "the circled / last answer or null", "legible": true/false}
Use plain text maths (^ for powers, sqrt(), /). If nothing handwritten is visible, return {"lines": [], "final_answer": null, "legible": true}.
OCR text from a second model (may contain errors, may include the printed problem):
"""

CHECK_PROMPT = """You are a teacher checking a student's work against the correct solution. Be exact and fair: equivalent forms
(2x = 6 vs x = 3, factored vs expanded, other valid methods, rounding) are CORRECT. Only flag the FIRST line that is actually wrong
(wrong algebra, arithmetic, sign, unit, formula, or a wrong assumption), not later lines that merely follow from it.
Write feedback in {lang_name}.

PROBLEM: {problem}
CORRECT SOLUTION (private): {solution}
STUDENT'S WORKING (numbered lines):
{lines}
STUDENT'S FINAL ANSWER: {final}

Return ONLY one JSON object:
{{"first_wrong_line": <1-based line number or null if all lines are fine>,
  "error_type": "short label, e.g. sign error / wrong formula / arithmetic slip / unit / missing step / none",
  "why": "one sentence for the TUTOR explaining exactly what is wrong in that line",
  "question_for_student": "a guiding question that makes the student find the slip themselves WITHOUT stating the correct value",
  "praise": "one specific thing the student did right",
  "final_answer_correct": true | false | null (null if no final answer written),
  "lines_ok": [line numbers that are correct]}}"""

ANSWER_PROMPT = """A student says their answer to a problem is: "{answer}".
CORRECT ANSWER (private): {final}
Is the student's answer equivalent (same value, allow rounding to 2-3 significant figures, equivalent forms and units)?
Return ONLY JSON: {{"correct": true|false, "close": true|false (right idea, small slip such as units, rounding or sign), "note": "<=12 words for the tutor naming only the TYPE of slip; never contain the correct value, its sign or its size"}}"""


def lang_name(lang):
    return "English"   # English-only voice: spoken hints/feedback are English whatever the problem language


# ---------------------------------------------------------------- solving (background)
def solve(session_id, problem, subject, lang, diagram):
    prompt = SOLVE_PROMPT.format(lang_name=lang_name(lang), subject=subject or "maths/physics", problem=problem,
                                 diagram=("DIAGRAM: " + diagram) if diagram else "")
    t0, err = time.time(), None
    for model in (SOLVER_MODEL, SOLVER_FALLBACK):
        for attempt in range(2):
            try:
                raw = map_client.chat([{"role": "user", "content": prompt}], model, max_tokens=3500, temperature=0.1 if attempt == 0 else 0.0)
                sol = parse_json(raw)
                if sol and isinstance(sol.get("hints"), dict) and sol.get("final_answer"):
                    with LOCK:
                        if S["id"] == session_id:
                            S.update(sol=sol, state="ready", error=None, model=model, verified=None)
                            S["done"].set()
                    if USE_VERIFY:
                        threading.Thread(target=verify, args=(session_id, problem, str(sol.get("final_answer"))), daemon=True).start()
                    log("solved with %s in %.1fs" % (model, time.time() - t0))
                    return
                err = "unparseable solution from %s" % model
            except Exception as e:  # noqa: BLE001
                err = "%s: %s" % (model, e)
            log("solve attempt failed:", err)
    with LOCK:
        if S["id"] == session_id:
            S.update(state="failed", error=err)
            S["done"].set()


def _nums(s):
    return [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*\.?\d*", s or "") if x.strip("-,.")]


def numbers_match(a, b):
    want, got = _nums(a), _nums(b)
    return bool(want) and bool(got) and all(any(abs(g - w) <= max(0.015 * abs(w), 0.005) for g in got) for w in want)


def verify(session_id, problem, final):
    """Independent second opinion from a different model; only flags a disagreement, never changes the solution."""
    try:
        raw = map_client.chat([{"role": "user", "content": "Solve this problem carefully (plain text). End with one line 'FINAL: <answer with units>'.\n" + problem}],
                              VERIFY_MODEL, max_tokens=5000)
        m = re.findall(r"FINAL:\s*(.+)", raw)
        if not m:
            return
        agree = numbers_match(final, m[-1])
        with LOCK:
            if S["id"] == session_id:
                S["verified"] = agree
        log("cross-check %s: solver=%r verifier=%r" % ("AGREE" if agree else "DISAGREE", final[:60], m[-1][:60]))
    except Exception as e:  # noqa: BLE001
        log("verify failed:", e)


def new_session(problem, subject, lang, diagram):
    with LOCK:
        S["id"] += 1
        sid = S["id"]
        S.update(problem=problem, subject=subject, lang=lang, diagram=diagram, sol=None, state="solving", error=None,
                 level=0, last="", attempts=0, wrong_checks=0, done=threading.Event())
    threading.Thread(target=solve, args=(sid, problem, subject, lang, diagram), daemon=True).start()
    return sid


def wait_solution(timeout=40):
    ev = S["done"]
    ev.wait(timeout)
    with LOCK:
        return S["sol"], S["state"], S["error"]


NO_PROBLEM = ("No problem is loaded yet. Ask the student to hold the problem flat in front of the camera, about 20 cm away, "
              "well lit, and call tutor_read_problem - or have them read it out and call tutor_set_problem.")
SOCRATIC = ("Tutor rules: speak English only, 1-2 short sentences, end with ONE question, never state the final "
            "answer or do the calculation for the student, and praise effort. ")


# ---------------------------------------------------------------- tools
def read_problem(args):
    t0 = time.time()
    jpeg, src = get_image(args)
    t1 = time.time()
    ocr_box, info_box = {}, {}

    def do_ocr():
        if USE_OCR:
            try:
                ocr_box["t"] = map_client.chat_image(jpeg, OCR_PROMPT, OCR_MODEL, 1200)
            except Exception as e:  # noqa: BLE001
                log("ocr failed:", e)

    th = threading.Thread(target=do_ocr)
    th.start()
    # Run MiniCPM-V on the picture itself in parallel with OCR; if OCR finishes first its text is not needed for V to work.
    try:
        raw = map_client.chat_image(jpeg, READ_PROMPT, VLM_MODEL, 1200)
    except Exception as e:  # noqa: BLE001
        raw = ""
        info_box["err"] = str(e)
    th.join(30)
    info = parse_json(raw) or {}
    ocr_text = ocr_box.get("t", "")
    problem = clean_text(info.get("problem_text") or "")
    ocr_text = clean_text(ocr_text)
    if info.get("is_problem") is not False and (substance(problem) < 8 or info.get("legible") is False) and substance(ocr_text) >= 8:
        problem = ocr_text  # OCR-only fallback
        info.setdefault("language", "zh" if is_cjk(problem) else "en")
    t2 = time.time()
    log("read_problem src=%s jpeg=%dB snap=%.1fs read=%.1fs ocr_len=%d vlm_err=%s" % (src, len(jpeg), t1 - t0, t2 - t1, len(ocr_text), info_box.get("err")))
    if info.get("is_problem") is False or substance(problem) < 8 or (info.get("legible") is False and info.get("confidence") == "low"):
        set_display("idle", "Hold the problem to the camera", "About 20 cm away, flat, well lit.")
        return ("I could not read a problem in the picture. Ask the student to hold the page flat, about 20 cm from the camera, "
                "with good light and the whole problem in view, then call tutor_read_problem again. (Or they can read it aloud "
                "and you call tutor_set_problem.)")
    lang = info.get("language") if info.get("language") in ("en", "zh") else ("zh" if is_cjk(problem) else "en")
    subject = info.get("subject") or "maths/physics"
    diagram = info.get("diagram") or ""
    new_session(problem, subject, lang, diagram)
    set_display("problem", "Problem" if lang == "en" else "题目", problem, 0)
    msg = ["PROBLEM LOADED (%s, reading confidence: %s). It is now shown on the screen." % (subject, info.get("confidence", "?")),
           "Problem: " + problem]
    if diagram:
        msg.append("Diagram: " + diagram)
    if info.get("student_work_present"):
        msg.append("The student's written working is also visible - use tutor_check_work when they ask you to check it.")
    if args.get("question"):
        msg.append("Student asked: " + str(args["question"]))
    if info.get("confidence") == "low":
        msg.append("Reading confidence is LOW: read the problem back and ask the student to confirm the numbers before going on.")
    msg.append("The worked solution is being prepared privately (do NOT solve it yourself or reveal the answer). " + SOCRATIC +
               "Now: briefly confirm what the problem asks, then ask the student what they think the first step is. "
               "If they are stuck call tutor_next_hint; when they have written something call tutor_check_work.")
    return "\n".join(msg)


def set_problem(args):
    text = str(args.get("problem_text") or "").strip()
    if len(text) < 6:
        return "problem_text is empty - ask the student to read the problem out in full."
    lang = "zh" if is_cjk(text) else "en"
    new_session(text, "maths/physics", lang, "")
    set_display("problem", "Problem" if lang == "en" else "题目", text, 0)
    return ("PROBLEM LOADED from the student's words and shown on the screen. Problem: " + text + "\n"
            "The worked solution is being prepared privately (do NOT solve it or reveal the answer). " + SOCRATIC +
            "Ask what the student thinks the first step is; use tutor_next_hint if they are stuck.")


def next_hint(args):
    if not S["problem"]:
        return NO_PROBLEM
    sol, state, err = wait_solution()
    if state != "ready":
        return ("The private solution is not available (%s). Fall back to asking guiding questions yourself, but do not guess the "
                "answer; if it keeps failing, suggest the student reload the problem with tutor_read_problem." % (err or "still working"))
    reveal = bool(args.get("reveal_answer"))
    with LOCK:
        if reveal:
            if S["level"] < MAX_LEVEL:
                return ("Not yet: the student has only had %d of %d hints. Give hint %d first with tutor_next_hint (without "
                        "reveal_answer). Only reveal the full solution after the worked step if they still ask for it." % (S["level"], MAX_LEVEL, S["level"] + 1))
            steps = sol.get("steps") or []
            lines = ["%s. %s %s %s" % (s.get("n", i + 1), s.get("what", ""), s.get("work", ""), ("=> " + str(s["result"])) if s.get("result") else "")
                     for i, s in enumerate(steps) if isinstance(s, dict)]
            body = "\n".join(lines) + "\nAnswer: " + str(sol.get("final_answer"))
            S["last"] = body
            set_display("solution", "Worked solution" if S["lang"] == "en" else "完整解答", body, MAX_LEVEL + 1)
            return ("FULL SOLUTION (the student asked after all hints): \n" + body + "\n" + SOCRATIC +
                    "Walk through it step by step in the student's language, checking understanding after each step, then suggest "
                    "a similar practice problem.")
        S["level"] = min(S["level"] + 1, MAX_LEVEL)
        lvl = S["level"]
        hints = sol.get("hints") or {}
        h = str(hints.get(str(lvl)) or hints.get(lvl) or sol.get("concept") or "")
        S["last"] = h
        lang = S["lang"]
    set_display("hint", ("Hint %d/%d" % (lvl, MAX_LEVEL)) if lang == "en" else ("提示 %d/%d" % (lvl, MAX_LEVEL)), h, lvl)
    label = {1: "question that points at the topic", 2: "nudge toward the method", 3: "set-up of the first equation",
             4: "WORKED STEP (last hint before the answer)"}[lvl]
    out = ["HINT %d of %d - %s (shown on screen): %s" % (lvl, MAX_LEVEL, label, h)]
    if args.get("student_message"):
        out.append("Student just said: %s - acknowledge it first." % args["student_message"])
    if S.get("verified") is False:
        out.append("CAUTION: a second model disagreed with the prepared solution. Stay with guiding questions, do not assert numbers, and suggest the student confirm the result with their teacher.")
    out.append(SOCRATIC + "Rephrase the hint in your own words as a guiding question. Do not read the hint number out.")
    if lvl >= MAX_LEVEL:
        out.append("That was the last hint. If the student still cannot continue, ask whether they want to see the full solution; only then call tutor_next_hint with reveal_answer=true.")
    return "\n".join(out)


def check_work(args):
    if not S["problem"]:
        return NO_PROBLEM
    jpeg, src = get_image(args)
    ocr_text = ""
    if USE_OCR:
        try:
            ocr_text = map_client.chat_image(jpeg, OCR_PROMPT, OCR_MODEL, 1200)
        except Exception as e:  # noqa: BLE001
            log("ocr failed:", e)
    raw = map_client.chat_image(jpeg, CHECK_READ_PROMPT + (ocr_text or "(none)")[:2500], VLM_MODEL, 1200)
    att = parse_json(raw) or {}
    lines = [str(x).strip() for x in (att.get("lines") or []) if str(x).strip()]
    if not lines or att.get("legible") is False:
        set_display("hint", "Check my work", "I can't see your working yet - hold it closer.", S["level"])
        return ("I could not see any readable handwritten working. Ask the student to write their steps, hold the page flat about "
                "20 cm from the camera in good light, and try tutor_check_work again.")
    sol, state, err = wait_solution()
    if state != "ready":
        return "The private solution is not ready (%s). Ask the student to explain their last step in words instead." % (err or "still working")
    numbered = "\n".join("%d. %s" % (i + 1, l) for i, l in enumerate(lines))
    solution_txt = json.dumps({"steps": sol.get("steps"), "final_answer": sol.get("final_answer")}, ensure_ascii=False)
    prompt = CHECK_PROMPT.format(lang_name=lang_name(S["lang"]), problem=S["problem"], solution=solution_txt, lines=numbered,
                                 final=att.get("final_answer") or "(none written)")
    verdict = None
    for model in (SOLVER_MODEL, SOLVER_FALLBACK):
        try:
            verdict = parse_json(map_client.chat([{"role": "user", "content": prompt}], model, max_tokens=2500))
            if verdict is not None:
                break
        except Exception as e:  # noqa: BLE001
            log("check failed:", model, e)
    if not verdict:
        return "Could not compare the work this time. Ask the student to read their last line aloud and talk it through with guiding questions."
    with LOCK:
        S["attempts"] += 1
        fw = verdict.get("first_wrong_line")
        S["last"] = ""
    out = ["WORK READ (%d lines):\n%s" % (len(lines), numbered)]
    if isinstance(fw, int) and 1 <= fw <= len(lines):
        with LOCK:
            S["wrong_checks"] += 1
        body = "Line %d: %s\n? %s" % (fw, lines[fw - 1], verdict.get("question_for_student", ""))
        set_display("check", "Check my work" if S["lang"] == "en" else "检查作业", body, S["level"])
        out.append("FIRST WRONG STEP: line %d  \"%s\"  (%s)." % (fw, lines[fw - 1], verdict.get("error_type", "error")))
        out.append("Why (tutor only, do not read out as the fix): %s" % verdict.get("why", ""))
        out.append("Guiding question to ask: %s" % verdict.get("question_for_student", ""))
        if verdict.get("lines_ok"):
            out.append("Lines that are fine: %s. Start by praising: %s" % (verdict.get("lines_ok"), verdict.get("praise", "")))
        out.append(SOCRATIC + "Tell the student which line to look at again and ask the guiding question; do NOT give the corrected line.")
    else:
        fac = verdict.get("final_answer_correct")
        set_display("check", "Check my work" if S["lang"] == "en" else "检查作业",
                    "All steps look right!" if S["lang"] == "en" else "每一步都正确！", S["level"])
        out.append("NO WRONG STEP FOUND. Final answer correct: %s. Praise: %s" % (fac, verdict.get("praise", "")))
        out.append(SOCRATIC + "Celebrate, then ask the student to explain in their own words why the method works, and offer a harder variation.")
    log("check_work src=%s lines=%d first_wrong=%s" % (src, len(lines), fw))
    return "\n".join(out)


def check_answer(args):
    if not S["problem"]:
        return NO_PROBLEM
    ans = str(args.get("answer") or "").strip()
    if not ans:
        return "Ask the student for their answer first."
    sol, state, err = wait_solution()
    if state != "ready":
        return "The private solution is not ready (%s); ask the student to show their working with tutor_check_work." % (err or "still working")
    final = str(sol.get("final_answer"))
    quick = numbers_match(final, ans)
    verdict = None
    if not quick:
        try:
            verdict = parse_json(map_client.chat([{"role": "user", "content": ANSWER_PROMPT.format(answer=ans, final=final)}], SOLVER_MODEL, max_tokens=1500))
        except Exception as e:  # noqa: BLE001
            log("check_answer failed:", e)
    correct = quick or bool(verdict and verdict.get("correct"))
    close = bool(verdict and verdict.get("close"))
    if correct:
        set_display("check", "Answer" if S["lang"] == "en" else "答案", "Correct!" if S["lang"] == "en" else "正确！", S["level"])
        return ("CORRECT. " + SOCRATIC + "Celebrate, then ask the student to explain how they got it and what they would do if a number changed.")
    set_display("check", "Answer" if S["lang"] == "en" else "答案", "Not quite - try again" if S["lang"] == "en" else "还不对，再想想", S["level"])
    note = (verdict or {}).get("note", "")
    return ("NOT CORRECT%s. %s Do NOT say the right value. %s" % (" (close - a small slip such as units, rounding or sign)" if close else "", note,
            "Ask them to walk through their steps, or offer to check their written work with tutor_check_work, or give the next hint with tutor_next_hint."))


def repeat(args):
    if not S["problem"]:
        return NO_PROBLEM
    return "CURRENT PROBLEM: %s\nLAST HINT (level %d/%d): %s\n%s" % (S["problem"], S["level"], MAX_LEVEL, S["last"] or "(none yet)", SOCRATIC)


ROUTES = {"/read_problem": read_problem, "/set_problem": set_problem, "/next_hint": next_hint,
          "/check_work": check_work, "/check_answer": check_answer, "/repeat": repeat}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, text):
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        log("http", fmt % args)

    def do_GET(self):
        if self.path == "/health":
            with LOCK:
                self._send(200, json.dumps({"ok": True, "credential": map_client.credential_mode(), "harness_running": harness_running(),
                                            "our_feeder_running": our_feeder_running(), "problem_loaded": bool(S["problem"]),
                                            "state": S["state"], "cross_check": S["verified"], "hint_level": S["level"], "solver": SOLVER_MODEL, "vlm": VLM_MODEL,
                                            "ocr": OCR_MODEL}))
        elif self.path == "/debug_session" and DEBUG:
            with LOCK:
                self._send(200, json.dumps({k: S.get(k) for k in ("problem", "subject", "lang", "diagram", "sol", "state", "error", "level")}, ensure_ascii=False))
        else:
            self._send(404, "not found")

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            args = json.loads(self.rfile.read(n) or b"{}") if n else {}
            fn = ROUTES.get(self.path)
            if not fn:
                return self._send(404, "not found")
            self._send(200, fn(args if isinstance(args, dict) else {}))
        except Exception as e:  # noqa: BLE001
            log("error", self.path, repr(e))
            self._send(200, "Tool error: %s. Tell the student it did not work this time and carry on with guiding questions, or try the tool once more." % e)


if __name__ == "__main__":
    try:
        os.remove(DISPLAY_FILE)      # no stale panel from an earlier session
    except OSError:
        pass
    log("tutor on 127.0.0.1:%d credential=%s solver=%s" % (PORT, map_client.credential_mode(), SOLVER_MODEL))
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
