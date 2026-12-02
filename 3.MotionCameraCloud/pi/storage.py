"""Storage cleanup: deletes the oldest recordings when space runs low."""
import os
import shutil
import time

MAX_MEDIA_GB = 20    # max space recordings may use
MIN_FREE_GB  = 3     # always keep this much free on the SD card
KEEP_DAYS    = 7     # delete recordings older than this (0 = off)

GB = 1024 ** 3


def _recordings(base):
    """Group photo + video by timestamp name, oldest first."""
    groups = {}
    for sub in ("photos", "videos"):
        folder = os.path.join(base, sub)
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                stem = os.path.splitext(name)[0]
                groups.setdefault(stem, []).append(path)
    return sorted(groups.items())   # YYYYMMDD_HHMMSS sorts by time


def cleanup(base, protect=None):
    """Delete oldest recordings until all rules are met. Never touches `protect`."""
    groups = [(s, f) for s, f in _recordings(base) if s != protect]
    used = sum(os.path.getsize(p) for _, files in groups for p in files)
    free = shutil.disk_usage(base).free
    cutoff = time.time() - KEEP_DAYS * 86400 if KEEP_DAYS else None

    deleted = 0
    for stem, files in groups:
        too_old = cutoff is not None and min(os.path.getmtime(p) for p in files) < cutoff
        if not (too_old or used > MAX_MEDIA_GB * GB or free < MIN_FREE_GB * GB):
            break
        for p in files:
            try:
                size = os.path.getsize(p)
                os.remove(p)
                used -= size
                free += size
            except OSError:
                pass
        deleted += 1

    if deleted:
        print(f"  cleanup: deleted {deleted} old recording(s) | "
              f"media {used / GB:.1f} GB | free {free / GB:.1f} GB")
