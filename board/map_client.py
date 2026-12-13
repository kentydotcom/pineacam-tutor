"""Minimal MAP (ModelBest) API client for the PineaCam tutor (stdlib only).

Credential order (see pineacam-docs/docs/02-模型API.md):
  1. MAP_API_KEY  - your personal MAP API key (recommended by the docs for your own programs).
                    Put it in /root/tutor/tutor.env on the board, never in the repo.
  2. Device binding fallback - if TUTOR_ALLOW_DEVICE_BINDING=1 (default) and no personal key is set,
                    reuse the board's QR-binding credential through the read-only map_demos helpers that
                    ship with CPM Harness (the same path the preinstalled MiniCPM-V app uses; requests
                    are signed with the board's device key). Nothing under /maixapp/modelbest is modified.
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

API_BASE = os.environ.get("MAP_API_BASE", "https://api.modelbest.cn").rstrip("/")
HARNESS_DIR = os.environ.get("TUTOR_HARNESS_DIR", "/maixapp/modelbest/current/apps/map_omni_cam2")
TIMEOUT = float(os.environ.get("TUTOR_MODEL_TIMEOUT", "60"))


def _personal_key():
    return os.environ.get("MAP_API_KEY", "").strip()


def _binding_modules():
    if HARNESS_DIR not in sys.path:
        sys.path.insert(0, HARNESS_DIR)
    from map_demos import config, devsig  # noqa: E402  (read-only import)
    return config, devsig


def credential_mode():
    if _personal_key():
        return "personal_key"
    if os.environ.get("TUTOR_ALLOW_DEVICE_BINDING", "1") == "1":
        try:
            config, _ = _binding_modules()
            if config.has_credentials():
                return "device_binding"
        except Exception:
            pass
    return None


def _post(path, payload):
    url = API_BASE + path
    key = _personal_key()
    if key:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + key}
        mk = lambda: urllib.request.Request(url, data=body, method="POST", headers=headers)
    elif credential_mode() == "device_binding":
        config, devsig = _binding_modules()
        creds = config.credentials()

        def mk():  # a retry needs a fresh nonce/timestamp/signature
            s = devsig.build(creds.signer, "POST", url, payload=payload, api_key=creds.api_key)
            return urllib.request.Request(s.url, data=s.body, method="POST", headers=s.headers)
    else:
        raise RuntimeError("no MAP credential: set MAP_API_KEY in /root/tutor/tutor.env or bind the board by QR")
    last = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(mk(), timeout=TIMEOUT) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError("MAP HTTP %s: %s" % (e.code, e.read()[:300].decode("utf-8", "replace")))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            time.sleep(0.7)
    raise RuntimeError("MAP network error: %r" % (last,))


def chat(messages, model, max_tokens=900, temperature=0.1):
    """Messages -> assistant text via POST /v1/chat/completions (reasoning_content is dropped)."""
    data = _post("/v1/chat/completions", {"model": model, "messages": messages, "max_tokens": max_tokens,
                                          "temperature": temperature, "stream": False})
    text = data["choices"][0]["message"].get("content")
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("empty MAP answer from %s" % model)
    return text


def chat_image(jpeg, prompt, model, max_tokens=900):
    """One image + text prompt -> text answer."""
    return chat([{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}},
    ]}], model, max_tokens)
