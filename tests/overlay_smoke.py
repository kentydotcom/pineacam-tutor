#!/usr/bin/env python3
"""Dev tool (board): (set TUTOR_NO_DISPLAY=0 to really drive the screen - only works when the launcher does not own it) feed synthetic 640x480 frames into feeder_display_overlay.py for a few seconds, with a sample panel, and
save the composed frame to /tmp/tutor/last_display.png.   flock /tmp/pineacam-camera.lock python3 overlay_smoke.py"""
import json
import os
import struct
import subprocess
import sys
import time

import numpy as np

os.makedirs("/tmp/tutor", exist_ok=True)
json.dump({"mode": "hint", "title": "Hint 2/4", "body": "Which formula connects speed, acceleration and distance? Try writing it down first.", "level": 2},
          open("/tmp/tutor/display.json", "w"))
open("/tmp/tutor/dump.req", "w").write("x")
env = dict(os.environ, TUTOR_NO_DISPLAY=os.environ.get("TUTOR_NO_DISPLAY", "1"), LD_LIBRARY_PATH="/usr/local/lib:/usr/lib:/opt/lib:/opt/usr/lib:/soc/lib")
p = subprocess.Popen([sys.executable, "/root/tutor/feeder_display_overlay.py"], stdin=subprocess.PIPE, env=env)
frame = np.zeros((480, 640, 3), np.uint8)
frame[:, :, 0] = np.linspace(0, 255, 640, dtype=np.uint8)[None, :]
frame[:, :, 2] = np.linspace(0, 255, 480, dtype=np.uint8)[:, None]
t0 = time.time()
n = 0
while time.time() - t0 < 4:
    d = frame.tobytes()
    p.stdin.write(struct.pack("<I", len(d)) + d)
    p.stdin.flush()
    n += 1
    time.sleep(0.07)
p.stdin.close()
p.wait(10)
print("frames sent", n, "exit", p.returncode, "dump exists", os.path.exists("/tmp/tutor/last_display.png"))
