#!/usr/bin/env python3
"""Run ON THE BOARD. Builds the CPM Harness config profile for the homework tutor. By default it only WRITES A PROFILE
(/root/tutor/o5_config.tutor.json) - it never touches the live /root/o5_config.json. Use activate.sh to swap it in.

  python3 /root/tutor/configure_harness.py                       # build the profile
  python3 /root/tutor/configure_harness.py --realtime-model MiniCPM-o-4.5-Realtime     # fallback model (see README)
  python3 /root/tutor/configure_harness.py --carry-key           # copy foreground.apiKey from the live config into the profile
  python3 /root/tutor/configure_harness.py --out /some/path.json

Follows docs/03: starts from a fresh copy of config.example.json (never a partial file), keeps foreground.protocolVersion "5" and
omniMode "video", then adds the tutor persona, the HTTP tools, our high-res camera feeder and the touchscreen overlay feeder.
No keys are written by default: Harness uses the QR binding, or a personal key you provide with set_key.sh / --carry-key.
"""
import argparse
import json
import os
import re

HARNESS = "/maixapp/modelbest/current/apps/map_omni_cam2"
LIVE = os.environ.get("TUTOR_LIVE_CONFIG", "/root/o5_config.json")
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = os.path.join(HERE, "tutor.env")


def env_key():
    try:
        for line in open(ENV, encoding="utf-8"):
            if line.startswith("MAP_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "o5_config.tutor.json"))
    ap.add_argument("--realtime-model", default=os.environ.get("TUTOR_REALTIME_MODEL", "minicpm-o5-realtime"),
                    help="realtime model ID in the foreground endpoint (default minicpm-o5-realtime)")
    ap.add_argument("--carry-key", action="store_true", help="copy foreground.apiKey from the live config")
    ap.add_argument("--no-overlay", action="store_true", help="do not install the touchscreen overlay feeder")
    ap.add_argument("--volume", type=int, default=int(os.environ.get("TUTOR_VOLUME", "45")))
    a = ap.parse_args()

    cfg = json.load(open(os.path.join(HARNESS, "config.example.json"), encoding="utf-8"))
    tools = json.load(open(os.path.join(HERE, "harness_tools.json"), encoding="utf-8"))
    fg = cfg["foreground"]
    fg["endpoint"] = re.sub(r"model=[^&]*", "model=" + a.realtime_model, fg["endpoint"])
    fg["taskPrompt"] = tools["taskPrompt"]
    fg["mode"] = "omni"                  # o5 also sees the camera
    fg["protocolVersion"] = "5"
    fg["omniMode"] = "video"
    fg["autoStartSession"] = False
    if os.environ.get("TUTOR_VOICE"):
        fg["voice"] = os.environ["TUTOR_VOICE"]
    key = env_key()                      # personal key stored by set_key.sh (board only)
    if a.carry_key and not key:
        try:
            key = json.load(open(LIVE, encoding="utf-8"))["foreground"].get("apiKey", "")
        except (OSError, ValueError, KeyError):
            key = ""
    if key:
        fg["apiKey"] = key
    cfg["audio"]["outputVolume"] = a.volume
    cfg["device"]["cameraFeederPath"] = os.path.join(HERE, "feeder_camera_snap.py")
    if not a.no_overlay:
        cfg["device"]["displayFeederPath"] = os.path.join(HERE, "feeder_display_overlay.py")
    cfg["tools"]["custom"]["http"] = tools["http"]
    tmp = a.out + ".tmp"
    old = os.umask(0o077)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.umask(old)
    os.replace(tmp, a.out)
    print("wrote profile %s (%d tools, realtime model %s, key %s)" % (a.out, len(tools["http"]), a.realtime_model, "present" if key else "none - uses QR binding"))


if __name__ == "__main__":
    main()
