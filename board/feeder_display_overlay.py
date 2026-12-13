#!/usr/bin/env python3
"""Display feeder for CPM Harness that overlays the tutor panel (problem / current hint / check result) on the touchscreen.

Harness composes the full 640x480 RGB888 screen and pushes it on stdin as [u32 LE len][len bytes] (see the official
feeder_display.py). We blend a translucent text panel from /tmp/tutor/display.json (written by tutor_server.py) onto the bottom
of every frame and then show it with maix display - so the student sees the transcribed problem and the current hint while
the voice agent talks. Falls back to plain pass-through if numpy / PIL / the font are unavailable.

Debug: touch /tmp/tutor/dump.req and the next composed frame is saved to /tmp/tutor/last_display.png.
"""
import json
import os
import signal
import struct
import sys
import time

W, H = 640, 480
if len(sys.argv) >= 3:
    W, H = int(sys.argv[1]), int(sys.argv[2])

STATE = os.environ.get("TUTOR_SNAP_DIR", "/tmp/tutor")
DISPLAY_JSON = os.path.join(STATE, "display.json")
DUMP_REQ = os.path.join(STATE, "dump.req")
DUMP_OUT = os.path.join(STATE, "last_display.png")
FONT_PATHS = [os.environ.get("TUTOR_FONT", ""), "/maixapp/share/font/SourceHanSansCN-Regular.otf",
              "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
POSITION = os.environ.get("TUTOR_PANEL", "bottom")      # bottom | top
ALPHA = int(os.environ.get("TUTOR_PANEL_ALPHA", "225"))  # 0-255 opacity of the panel
ACCENT = {"problem": (40, 110, 220), "hint": (230, 150, 20), "check": (40, 160, 90), "solution": (140, 80, 200)}

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
except Exception:  # noqa: BLE001
    np = None


def load_font(size):
    for p in FONT_PATHS:
        if p and os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def wrap(draw, text, font, width):
    """Wrap on spaces for Latin text and between any two CJK characters."""
    lines = []
    for para in str(text).split("\n"):
        cur = ""
        for token in _tokens(para):
            if draw.textlength(cur + token, font=font) <= width or not cur:
                cur += token
            else:
                lines.append(cur.rstrip())
                cur = token.lstrip()
        lines.append(cur.rstrip())
    return lines


def _tokens(s):
    out, word = [], ""
    for ch in s:
        if ord(ch) > 0x2E80:           # CJK: every character is a break opportunity
            if word:
                out.append(word); word = ""
            out.append(ch)
        elif ch == " ":
            out.append(word + " "); word = ""
        else:
            word += ch
    if word:
        out.append(word)
    return out


def render_panel(state, width=W, max_h=210):
    """Returns (RGB uint8 array of shape (h, width, 3), h) or None when nothing should be shown."""
    if np is None or not state or state.get("mode") in (None, "idle") and not state.get("body"):
        return None
    mode = state.get("mode", "hint")
    title, body = str(state.get("title", "")), str(state.get("body", ""))
    pad = 10
    for size in (26, 23, 20, 17, 15):
        font, tfont = load_font(size), load_font(max(14, size - 4))
        dummy = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        lines = wrap(dummy, body, font, width - 2 * pad)
        lh = int(size * 1.3)
        h = 30 + len(lines) * lh + pad
        if h <= max_h or size == 15:
            break
    if h > max_h:
        keep = (max_h - 30 - pad) // lh
        lines = lines[:keep]
        lines[-1] = lines[-1][:-1] + "…"
        h = max_h
    img = Image.new("RGB", (width, h), (14, 18, 30))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, width, 28], fill=ACCENT.get(mode, (90, 90, 90)))
    d.text((pad, 1), title, font=tfont, fill=(255, 255, 255))
    y = 30
    for ln in lines:
        d.text((pad, y), ln, font=font, fill=(245, 245, 245))
        y += lh
    return np.asarray(img, dtype=np.uint8), h


def blend(frame, panel, h):
    """frame: (H,W,3) uint8 (modified in place)."""
    y0 = H - h if POSITION == "bottom" else 0
    region = frame[y0:y0 + h].astype(np.uint16)
    out = (region * (255 - ALPHA) + panel.astype(np.uint16) * ALPHA) >> 8
    frame[y0:y0 + h] = out.astype(np.uint8)


def main():
    dry = os.environ.get("TUTOR_NO_DISPLAY") == "1"   # test mode: compose and dump frames, do not open the screen
    if not dry:
        from maix import display, image  # imported late so the render code can be tested off-board
    running = [True]

    def stop(*_):
        running[0] = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    disp = None if dry else display.Display(width=W, height=H)
    raw = sys.stdin.buffer
    frame_len = W * H * 3
    panel, mtime, last_poll = None, 0.0, 0.0
    try:
        while running[0]:
            hdr = raw.read(4)
            if not hdr or len(hdr) < 4:
                break
            (ln,) = struct.unpack("<I", hdr)
            if ln != frame_len:
                remain = ln
                while remain > 0:
                    chunk = raw.read(min(remain, 1 << 20))
                    if not chunk:
                        return
                    remain -= len(chunk)
                continue
            data = raw.read(ln)
            if len(data) < ln:
                break
            now = time.time()
            if np is not None and now - last_poll > 0.25:
                last_poll = now
                try:
                    mt = os.path.getmtime(DISPLAY_JSON)
                    if mt != mtime:
                        mtime = mt
                        panel = render_panel(json.load(open(DISPLAY_JSON, encoding="utf-8")))
                except (OSError, ValueError):
                    panel = None if not os.path.exists(DISPLAY_JSON) else panel
            try:
                if panel is not None:
                    arr = np.frombuffer(data, dtype=np.uint8).reshape(H, W, 3).copy()
                    blend(arr, panel[0], panel[1])
                    data = arr.tobytes()
                if os.path.exists(DUMP_REQ) and np is not None:
                    Image.frombytes("RGB", (W, H), data).save(DUMP_OUT)
                    os.remove(DUMP_REQ)
                if disp is not None:
                    disp.show(image.from_bytes(W, H, image.Format.FMT_RGB888, data, copy=False))
            except Exception as e:  # noqa: BLE001
                print("[tutor display] frame failed: %r" % (e,), file=sys.stderr, flush=True)
    finally:
        try:
            if disp is not None:
                disp.close()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    main()
