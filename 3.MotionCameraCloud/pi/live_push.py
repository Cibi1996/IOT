"""Pushes the live view to the MotionCam backend, only while someone is watching.

The Pi never listens on a port for the live view. It asks the backend (HTTPS +
device key) whether anyone is watching; if so, it streams JPEG frames out.
Uses the same uploader.env as uploader.py.
"""
import logging
import threading
import time

import requests

from uploader import load_config

log = logging.getLogger("live")

LIVE_FPS = 10              # frames per second sent to the server (saves CPU/Wi-Fi)
MAX_PUSH_SECONDS = 300     # start a fresh upload request every 5 minutes


class LivePusher:
    def __init__(self, stream_output):
        """stream_output: object with .frame (latest JPEG bytes) and .condition."""
        self.out = stream_output
        self.cfg = load_config()
        self.wanted = threading.Event()

    def _session(self) -> requests.Session:
        s = requests.Session()               # one per thread (Session isn't thread-safe)
        s.headers["X-Device-Key"] = self.cfg["DEVICE_KEY"]
        s.verify = self.cfg["CA_CERT"]       # trust ONLY our server's CA
        return s

    def start(self) -> None:
        threading.Thread(target=self._demand_loop, name="live-demand", daemon=True).start()
        threading.Thread(target=self._push_loop, name="live-push", daemon=True).start()
        log.info("live view: waiting for viewers")

    # Ask the server whether anyone is watching (long-poll, ~25 s per request)
    def _demand_loop(self) -> None:
        s = self._session()
        url = f"{self.cfg['SERVER_URL']}/api/device/live/demand"
        backoff = 5
        while True:
            # Idle: wait on the server for a viewer. Streaming: quick check, so
            # the camera stops within a few seconds after the last viewer leaves.
            wait = 0 if self.wanted.is_set() else 25
            try:
                r = s.get(url, params={"wait": wait}, timeout=40)
                if r.status_code == 200:
                    backoff = 5
                    if r.json().get("wanted"):
                        self.wanted.set()
                        time.sleep(3)        # someone is watching: re-check every few seconds
                    else:
                        self.wanted.clear()
                    continue
                log.warning("live demand check: HTTP %s", r.status_code)
            except requests.RequestException as e:
                log.warning("live demand check failed: %s", type(e).__name__)
            self.wanted.clear()
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)

    # Length-prefixed JPEG frames: [4-byte size][JPEG][4-byte size][JPEG]...
    def _frames(self):
        started = time.monotonic()
        min_gap = 1 / LIVE_FPS
        last_sent = 0.0
        while self.wanted.is_set() and time.monotonic() - started < MAX_PUSH_SECONDS:
            with self.out.condition:
                self.out.condition.wait(timeout=2)
                frame = self.out.frame
            now = time.monotonic()
            if frame is None or now - last_sent < min_gap:
                continue
            last_sent = now
            frame = bytes(frame)
            yield len(frame).to_bytes(4, "big") + frame

    def _push_loop(self) -> None:
        s = self._session()
        url = f"{self.cfg['SERVER_URL']}/api/device/live"
        while True:
            self.wanted.wait()
            log.info("live view: viewer connected, streaming")
            try:
                r = s.post(url, data=self._frames(),
                           headers={"Content-Type": "application/octet-stream"},
                           timeout=(10, 30))
                if r.status_code not in (200, 204):
                    log.warning("live push: HTTP %s", r.status_code)
                    time.sleep(5)
            except requests.RequestException as e:
                log.warning("live push failed: %s", type(e).__name__)
                time.sleep(5)
            if not self.wanted.is_set():
                log.info("live view: no viewers, paused")
