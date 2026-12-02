#!/usr/bin/env python3
"""V1 + Live: camera-only motion detection, 3s pre-recording (H.264),
live view pushed securely to the MotionCam backend, automatic storage cleanup.

Changes from the earlier version: the local web server on port 8000 is gone.
The live view now goes out over HTTPS with the device key (live_push.py), only
while someone is watching in the web app. Nothing on the Pi listens for it.
"""
import io
import logging
import os
import threading
import time
from datetime import datetime

import numpy as np
from picamera2 import Picamera2
from picamera2.encoders import H264Encoder, MJPEGEncoder
from picamera2.outputs import CircularOutput, FileOutput

from storage import cleanup

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("motion")

# ---------- Settings ----------
BASE      = os.path.expanduser("~/cctv/media")
PHOTO_DIR = os.path.join(BASE, "photos")
VIDEO_DIR = os.path.join(BASE, "videos")
FPS            = 15
PRE_SECONDS    = 3      # seconds kept from before the motion
POST_SECONDS   = 5      # keep recording this long after motion stops
MAX_CLIP       = 60     # max clip length in seconds
PIXEL_DIFF     = 25     # how much a pixel must change to count
MOTION_LEVEL   = 0.01   # fraction of pixels changed (0.01 = 1%)
CLEANUP_EVERY  = 60     # seconds between storage checks

os.makedirs(PHOTO_DIR, exist_ok=True)
os.makedirs(VIDEO_DIR, exist_ok=True)


class StreamingOutput(io.BufferedIOBase):
    """Holds the latest live-view JPEG and wakes up the pusher when a new one arrives."""
    def __init__(self):
        self.frame = None
        self.condition = threading.Condition()

    def write(self, buf):
        with self.condition:
            self.frame = buf
            self.condition.notify_all()


# ---------- Camera setup ----------
picam2 = Picamera2()
config = picam2.create_video_configuration(
    main={"size": (1280, 720)},                       # recording + photos
    lores={"size": (640, 480), "format": "YUV420"},   # live view + detection
    controls={"FrameRate": FPS},
)
picam2.configure(config)

# Recording encoder: keeps the last few seconds in memory
rec_encoder = H264Encoder(bitrate=1_500_000, repeat=True, iperiod=FPS)
rec_encoder.output = CircularOutput(buffersize=PRE_SECONDS * FPS)

# Live view encoder
stream_out = StreamingOutput()
stream_encoder = MJPEGEncoder()

picam2.start()
picam2.start_encoder(rec_encoder)
picam2.start_encoder(stream_encoder, FileOutput(stream_out), name="lores")

# Live view (needs uploader.env; motion recording works without it)
try:
    from live_push import LivePusher
    LivePusher(stream_out).start()
except SystemExit as e:
    log.warning("live view disabled: %s", e)
except Exception:
    log.exception("live view disabled")

time.sleep(2)

# ---------- Motion loop ----------
prev = None
recording = False
stamp = None
last_motion = 0.0
clip_start = 0.0
last_cleanup = 0.0   # 0 -> runs a cleanup check right at startup

log.info("Motion camera running (Ctrl+C to stop)")

try:
    while True:
        # Y (brightness) plane of 640x480, downscaled to 320x240 for detection
        frame = picam2.capture_array("lores")[:480:2, :640:2].astype(np.int16)

        if prev is not None:
            changed = (np.abs(frame - prev) > PIXEL_DIFF).mean()
            now = time.time()

            if changed > MOTION_LEVEL:
                last_motion = now
                if not recording:
                    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    rec_encoder.output.fileoutput = os.path.join(VIDEO_DIR, stamp + ".h264")
                    rec_encoder.output.start()   # writes buffered 3s, keeps recording
                    picam2.capture_file(os.path.join(PHOTO_DIR, stamp + ".jpg"))
                    recording = True
                    clip_start = now
                    log.info("MOTION (%.1f%%) -> recording %s", changed * 100, stamp)

            if recording and (now - last_motion > POST_SECONDS
                              or now - clip_start > MAX_CLIP):
                rec_encoder.output.stop()
                recording = False
                log.info("  recording saved")

        prev = frame

        # Storage cleanup (never deletes the clip being recorded)
        if time.time() - last_cleanup > CLEANUP_EVERY:
            cleanup(BASE, protect=stamp if recording else None)
            last_cleanup = time.time()

        time.sleep(0.1)

except KeyboardInterrupt:
    log.info("Stopping...")
finally:
    if recording:
        rec_encoder.output.stop()
    picam2.stop_encoder()
    picam2.stop()
