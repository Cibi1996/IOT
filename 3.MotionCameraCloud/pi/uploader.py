#!/usr/bin/env python3
"""MotionCam uploader: sends finished motion photos/videos from the Pi to the backend.

Runs next to motion_v1_live.py. It never deletes recordings (storage.py does that).
If the laptop is off, files wait on the SD card and are uploaded later.

Config: uploader.env in the same folder as this script (must be chmod 600):
    SERVER_URL=https://192.168.1.10
    DEVICE_KEY=mcd_...
    CA_CERT=/home/pi/cam/motioncam-ca.crt
"""
import json
import logging
import os
import stat
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / "uploader.env"
MEDIA = Path.home() / "cctv" / "media"
STATE_FILE = Path.home() / "cctv" / "uploaded.json"   # outside media/, so cleanup ignores it

SCAN_EVERY = 5         # seconds between folder scans
SETTLE_SECONDS = 10    # file unchanged this long = recording finished
MAX_BACKOFF = 120      # seconds, when the server is unreachable
FPS = 15               # must match FPS in motion_v1_live.py

# kind -> (sub-folder, extension); photos first so a video finds its event's photo
KINDS = {"photo": ("photos", ".jpg"), "video": ("videos", ".h264")}

log = logging.getLogger("uploader")


class ServerUnavailable(Exception):
    """Temporary problem (network down, laptop off, server error): retry later."""


# ---------- config ----------
def load_config() -> dict:
    if not ENV_FILE.exists():
        sys.exit(f"Missing {ENV_FILE}. Create it (see the top of this script).")
    if ENV_FILE.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        sys.exit(f"{ENV_FILE} is readable by other users. Run: chmod 600 {ENV_FILE}")

    cfg = {}
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            cfg[key.strip()] = value.strip()

    for key in ("SERVER_URL", "DEVICE_KEY", "CA_CERT"):
        if not cfg.get(key):
            sys.exit(f"{key} is missing in {ENV_FILE}")
    if not cfg["SERVER_URL"].startswith("https://"):
        sys.exit("SERVER_URL must start with https:// (the device key must never travel unencrypted)")
    if not Path(cfg["CA_CERT"]).is_file():
        sys.exit(f"CA_CERT file not found: {cfg['CA_CERT']}")
    cfg["SERVER_URL"] = cfg["SERVER_URL"].rstrip("/")
    return cfg


# ---------- upload state ----------
def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state: dict) -> None:
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    os.replace(tmp, STATE_FILE)      # atomic: never a half-written file


# ---------- work ----------
def pending_files(state: dict) -> list[tuple[str, Path]]:
    """Finished files not yet uploaded, oldest event first."""
    now = time.time()
    found = []
    for kind, (sub, ext) in KINDS.items():
        folder = MEDIA / sub
        if not folder.is_dir():
            continue
        for f in folder.glob(f"*{ext}"):
            if f.name in state:
                continue
            try:
                if now - f.stat().st_mtime < SETTLE_SECONDS:
                    continue         # still being recorded
            except FileNotFoundError:
                continue             # removed by cleanup meanwhile
            found.append((kind, f))
    order = list(KINDS)
    return sorted(found, key=lambda kf: (kf[1].stem, order.index(kf[0])))


def captured_at(stem: str) -> str:
    """'20261202_143015' -> ISO time with the Pi's timezone, e.g. 2026-12-02T14:30:15+05:30."""
    return datetime.strptime(stem, "%Y%m%d_%H%M%S").astimezone().isoformat()


def upload(session: requests.Session, cfg: dict, kind: str, path: Path) -> str:
    """Returns 'ok' or 'rejected'. Raises ServerUnavailable for retryable problems."""
    try:
        when = captured_at(path.stem)
    except ValueError:
        log.warning("skipping %s: name is not a timestamp", path.name)
        return "rejected"

    try:
        with open(path, "rb") as fh:
            r = session.post(
                f"{cfg['SERVER_URL']}/api/device/media",
                params={"kind": kind, "captured_at": when, "fps": FPS},
                data=fh,                                   # streamed, not loaded into RAM
                headers={"Content-Type": "application/octet-stream"},
                timeout=(10, 300),
            )
    except FileNotFoundError:
        return "rejected"                                  # deleted by cleanup meanwhile
    except requests.exceptions.SSLError as e:
        # Never fall back to an unverified connection
        raise ServerUnavailable(f"TLS verification failed: {e}") from e
    except requests.RequestException as e:
        raise ServerUnavailable(type(e).__name__) from e

    if r.status_code in (200, 201):
        dup = " (already on server)" if r.json().get("duplicate") else ""
        log.info("uploaded %s %s%s", kind, path.name, dup)
        return "ok"
    if r.status_code == 401:
        raise ServerUnavailable("device key rejected (revoked or wrong DEVICE_KEY?)")
    if r.status_code in (400, 413, 415, 422):
        log.error("server rejected %s (%s): %s", path.name, r.status_code, r.text[:200])
        return "rejected"                                  # retrying won't help
    raise ServerUnavailable(f"HTTP {r.status_code}")


def run_once(session: requests.Session, cfg: dict, state: dict) -> None:
    # Forget files that no longer exist (removed by storage cleanup)
    existing = {f.name for sub, _ in KINDS.values() if (MEDIA / sub).is_dir()
                for f in (MEDIA / sub).iterdir()}
    for name in [n for n in state if n not in existing]:
        del state[name]

    for kind, path in pending_files(state):
        state[path.name] = upload(session, cfg, kind, path)
        save_state(state)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()

    session = requests.Session()
    session.headers["X-Device-Key"] = cfg["DEVICE_KEY"]
    session.verify = cfg["CA_CERT"]                        # trust ONLY our server's CA

    try:
        r = session.get(f"{cfg['SERVER_URL']}/api/device/ping", timeout=10)
        log.info("server check: HTTP %s %s", r.status_code, r.text[:100])
    except requests.RequestException as e:
        log.warning("server not reachable yet (%s); will keep retrying", type(e).__name__)

    state = load_state()
    backoff = SCAN_EVERY
    log.info("watching %s", MEDIA)
    while True:
        try:
            run_once(session, cfg, state)
            backoff = SCAN_EVERY
        except ServerUnavailable as e:
            log.warning("upload paused: %s; retrying in %ss", e, backoff)
            backoff = min(backoff * 2, MAX_BACKOFF)
        time.sleep(backoff)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
