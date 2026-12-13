#!/usr/bin/env python3
"""Camera feeder for CPM Harness with a HIGH-RES snapshot hook (PineaCam homework tutor).

CPM Harness owns the camera while it runs (only one program may open it, docs/04). Harness lets you
supply your own camera feeder via device.cameraFeederPath in /root/o5_config.json. This feeder speaks the
stdout protocol Harness expects:

    stdout: [u32 LE len][len bytes RGB888 w*h*3]   (args: [width height] [--fps N] [--hmirror] [--vflip])

The camera is opened at TUTOR_CAP_RES (default 1280x960) so that handwriting and small print are legible;
every frame is downscaled to the width x height Harness asked for (512x384) before it goes down the pipe.
When /tmp/tutor/snap.req exists the current FULL-RES frame is written as a JPEG to /tmp/tutor/snap.jpg
(atomic rename) and the request file is removed. The tutor HTTP tool uses this to read the homework page
without fighting Harness for the camera.
"""
import os
import signal
import struct
import sys
import time

# libmaix native logs go to fd 1; move the frame pipe to a spare fd before importing maix.
PIPE = os.dup(1)
os.dup2(os.open("/dev/null", os.O_WRONLY), 1)

from maix import camera, image  # noqa: E402
from maix._maix.camera import AeMode  # noqa: E402

SNAP_DIR = os.environ.get("TUTOR_SNAP_DIR", "/tmp/tutor")
REQ = os.path.join(SNAP_DIR, "snap.req")
OUT = os.path.join(SNAP_DIR, "snap.jpg")
QUALITY = int(os.environ.get("TUTOR_SNAP_QUALITY", "90"))
CAP_W, CAP_H = [int(x) for x in os.environ.get("TUTOR_CAP_RES", "1280x960").lower().split("x")]

args = sys.argv[1:]
W, H = 512, 384
if len(args) >= 2 and args[0].isdigit():
    W, H = int(args[0]), int(args[1])
    args = args[2:]
FPS = 30
if "--fps" in args:
    FPS = int(args[args.index("--fps") + 1])

cam = camera.Camera(CAP_W, CAP_H, image.Format.FMT_RGB888)
cam.set_fps(FPS)            # constructor fps is ignored on this board
cam.exp_mode(AeMode.Auto)   # set_fps switches exposure to manual; restore auto
if "--hmirror" in args:
    cam.hmirror(1)
if "--vflip" in args:
    cam.vflip(1)

def _term(*_):
    raise KeyboardInterrupt   # SIGTERM -> leave the loop so cam.close() runs (an unclosed camera sticks: 'vi init failed')


signal.signal(signal.SIGTERM, _term)
os.makedirs(SNAP_DIR, exist_ok=True)
out = os.fdopen(PIPE, "wb", buffering=0)
last_check = 0.0
try:
    while True:
        img = cam.read(block=False)
        if img is None:
            time.sleep(0.005)
            continue
        now = time.time()
        if now - last_check > 0.1:
            last_check = now
            if os.path.exists(REQ):
                try:
                    tmp = OUT + ".tmp"
                    with open(tmp, "wb") as f:
                        f.write(img.to_jpeg(QUALITY).to_bytes())
                    os.replace(tmp, OUT)
                finally:
                    try:
                        os.remove(REQ)
                    except OSError:
                        pass
        small = img if (img.width() == W and img.height() == H) else img.resize(W, H)
        data = small.to_bytes()
        out.write(struct.pack("<I", len(data)))
        out.write(data)
        out.flush()
except (BrokenPipeError, KeyboardInterrupt):
    pass
finally:
    try:
        cam.close()
    except Exception:
        pass
