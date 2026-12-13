#!/usr/bin/env python3
"""Dev tool (board): run feeder_camera_snap.py like CPM Harness would and drain its frame pipe for N seconds, so the tutor tool
server can be tested against the real camera without a Harness session.   flock /tmp/pineacam-camera.lock python3 feeder_consumer.py 25"""
import os
import struct
import subprocess
import sys
import time

secs = float(sys.argv[1]) if len(sys.argv) > 1 else 20
env = dict(os.environ, LD_LIBRARY_PATH="/usr/local/lib:/usr/lib:/opt/lib:/opt/usr/lib:/soc/lib")
p = subprocess.Popen([sys.executable, "/root/tutor/feeder_camera_snap.py", "512", "384", "--fps", "15"], stdout=subprocess.PIPE, env=env)
n, t0, bad = 0, time.time(), 0
while time.time() - t0 < secs:
    h = p.stdout.read(4)
    if len(h) < 4:
        break
    (ln,) = struct.unpack("<I", h)
    d = p.stdout.read(ln)
    bad += ln != 512 * 384 * 3
    n += 1
print("frames=%d fps=%.1f bad=%d" % (n, n / (time.time() - t0), bad), flush=True)
p.stdout.close()      # closing the pipe makes the feeder exit through its cleanup path (cam.close())
p.wait(15)
