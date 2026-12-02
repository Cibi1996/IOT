"""Media files on disk + background H.264 -> MP4 processing."""
import asyncio
import logging
import os
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from .config import get_settings
from .db import SessionLocal
from .models import Media

log = logging.getLogger("motioncam.media")
settings = get_settings()

MEDIA_ROOT = Path(settings.media_root)

KINDS = {
    "photo": {"ext": ".jpg", "content_type": "image/jpeg", "max_mb": settings.max_photo_mb},
    "video": {"ext": ".h264", "content_type": "video/h264", "max_mb": settings.max_video_mb},
}


def new_relative_path(kind: str, captured_at: datetime, media_id: uuid.UUID) -> str:
    """Server-chosen file name: the uploader never controls any part of the path."""
    return f"{kind}s/{captured_at:%Y/%m}/{media_id}{KINDS[kind]['ext']}"


def absolute(rel: str) -> Path:
    """Resolve a stored relative path, refusing anything outside the media root."""
    root = MEDIA_ROOT.resolve()
    path = (root / rel).resolve()
    if not path.is_relative_to(root):
        raise ValueError("path escapes media root")
    return path


def looks_valid(kind: str, head: bytes) -> bool:
    """Check the file's first bytes (magic numbers), not what the client claims."""
    if kind == "photo":
        return head.startswith(b"\xff\xd8\xff")                       # JPEG
    return head.startswith(b"\x00\x00\x00\x01") or head.startswith(b"\x00\x00\x01")  # H.264 Annex B


# ---------- video processing ----------
_slots = asyncio.Semaphore(settings.video_workers)
_tasks: set[asyncio.Task] = set()


async def _run(args: list[str], timeout: float) -> tuple[int, bytes]:
    # Argument list, never a shell string -> no command injection
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return -1, b"timeout"
    return proc.returncode, out if proc.returncode == 0 else err


async def process_video(media_id: uuid.UUID) -> None:
    """Wrap the raw H.264 stream into a browser-playable MP4 (no re-encoding)."""
    async with _slots, SessionLocal() as db:
        media = await db.get(Media, media_id)
        if media is None or media.status != "processing":
            return

        src = absolute(media.path)
        dst_rel = media.path.removesuffix(".h264") + ".mp4"
        dst = absolute(dst_rel)
        tmp = dst.with_name(dst.name + ".part")

        code, msg = await _run([
            "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-framerate", str(media.fps or 15), "-i", str(src),
            "-c", "copy", "-movflags", "+faststart", "-f", "mp4", str(tmp),
        ], timeout=300)

        if code != 0:
            log.error("ffmpeg failed for %s: %s", media_id, msg[-500:])
            tmp.unlink(missing_ok=True)
            media.status = "failed"
            await db.commit()
            return

        code, out = await _run([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(tmp),
        ], timeout=30)
        try:
            media.duration_seconds = round(float(out.strip()), 2) if code == 0 else None
        except ValueError:
            media.duration_seconds = None

        os.replace(tmp, dst)
        src.unlink(missing_ok=True)
        media.path = dst_rel
        media.content_type = "video/mp4"
        media.size_bytes = dst.stat().st_size
        media.status = "ready"
        await db.commit()
        log.info("video %s ready (%.1fs)", media_id, media.duration_seconds or 0)


def schedule_video(media_id: uuid.UUID) -> None:
    task = asyncio.create_task(process_video(media_id))
    _tasks.add(task)                      # keep a reference until done
    task.add_done_callback(_tasks.discard)


async def resume_pending() -> None:
    """After a restart, finish any videos that were still being processed."""
    async with SessionLocal() as db:
        ids = (await db.execute(
            select(Media.id).where(Media.status == "processing"))).scalars().all()
    for media_id in ids:
        schedule_video(media_id)
    if ids:
        log.info("resumed %d pending video(s)", len(ids))
