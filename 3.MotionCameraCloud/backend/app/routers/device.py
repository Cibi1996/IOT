"""Endpoints the camera (Pi) calls. Authenticated with X-Device-Key."""
import asyncio
import hashlib
import os
import uuid
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import ClientDisconnect

from ..db import get_session
from ..deps import get_current_device
from ..live import channel
from ..media_store import KINDS, absolute, looks_valid, new_relative_path, schedule_video
from ..models import Device, Media, MotionEvent, utcnow

router = APIRouter(prefix="/api/device", tags=["device"])


@router.get("/ping")
async def ping(device: Device = Depends(get_current_device),
               db: AsyncSession = Depends(get_session)):
    """Lets the Pi check its key and connectivity."""
    await db.commit()   # saves last_seen_at
    return {"device": device.name, "status": "ok"}


MAX_LIVE_FRAME = 1_000_000   # bytes; a 640x480 JPEG is ~30-60 KB


@router.get("/live/demand")
async def live_demand(wait: int = Query(25, ge=0, le=25),
                      device: Device = Depends(get_current_device),
                      db: AsyncSession = Depends(get_session)):
    """Is anyone watching the live view? Waits up to `wait` seconds for a viewer
    (long-poll). wait=0 answers immediately (used while already streaming)."""
    await db.commit()                      # save last_seen_at, release the DB connection
    channel.camera_checked_in(device.name)
    wanted = await channel.wait_for_viewer(timeout=wait) if wait else channel.viewers > 0
    channel.camera_checked_in(device.name)
    return {"wanted": wanted}


@router.post("/live", status_code=status.HTTP_204_NO_CONTENT)
async def live_push(request: Request,
                    device: Device = Depends(get_current_device),
                    db: AsyncSession = Depends(get_session)):
    """Streamed body of length-prefixed JPEG frames: [4-byte big-endian size][JPEG]..."""
    await db.commit()
    buf = bytearray()
    try:
        async for chunk in request.stream():
            buf += chunk
            while len(buf) >= 4:
                size = int.from_bytes(buf[:4], "big")
                if not 0 < size <= MAX_LIVE_FRAME:
                    raise HTTPException(400, "Bad frame size")
                if len(buf) < 4 + size:
                    break
                frame = bytes(buf[4:4 + size])
                del buf[:4 + size]
                if not frame.startswith(b"\xff\xd8"):
                    raise HTTPException(415, "Live frames must be JPEG")
                await channel.publish(frame, device.name)
    except ClientDisconnect:
        pass


@router.post("/media", status_code=status.HTTP_201_CREATED)
async def upload_media(
    request: Request,
    response: Response,
    kind: Literal["photo", "video"],
    captured_at: datetime,
    fps: int = Query(15, ge=1, le=60),
    device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_session),
):
    """Raw upload: the request body IS the file (Content-Type: application/octet-stream).
    Streamed to disk in chunks, so large videos never sit in memory."""
    if captured_at.tzinfo is None:
        raise HTTPException(422, "captured_at must include a timezone, e.g. 2026-12-02T14:30:15+05:30")
    now = utcnow()
    if not (now - timedelta(days=60) <= captured_at <= now + timedelta(minutes=10)):
        raise HTTPException(422, "captured_at is out of range")

    limit = KINDS[kind]["max_mb"] * 1024 * 1024
    declared = request.headers.get("content-length")
    if declared is not None and (not declared.isdigit() or int(declared) > limit):
        raise HTTPException(413, f"File too large (max {KINDS[kind]['max_mb']} MB)")

    media_id = uuid.uuid4()
    rel = new_relative_path(kind, captured_at, media_id)
    dest = absolute(rel)
    tmp = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)

    digest = hashlib.sha256()
    size = 0
    head = b""
    try:
        with open(tmp, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:   # enforced while streaming, not just by header
                    raise HTTPException(413, f"File too large (max {KINDS[kind]['max_mb']} MB)")
                if len(head) < 16:
                    head += chunk[: 16 - len(head)]
                digest.update(chunk)
                await asyncio.to_thread(f.write, chunk)
        if size == 0:
            raise HTTPException(400, "Empty upload")
        if not looks_valid(kind, head):
            raise HTTPException(415, f"Not a valid {kind} file")
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise

    sha = digest.hexdigest()

    # Same file uploaded again (Pi retry) -> return the existing record
    existing = (await db.execute(
        select(Media).where(Media.device_id == device.id, Media.sha256 == sha)
    )).scalar_one_or_none()
    if existing is not None:
        tmp.unlink(missing_ok=True)
        await db.commit()
        response.status_code = status.HTTP_200_OK
        return {"id": existing.id, "status": existing.status, "duplicate": True}

    os.replace(tmp, dest)

    # Photo and video of one motion trigger share the same event
    await db.execute(
        insert(MotionEvent)
        .values(id=uuid.uuid4(), device_id=device.id, started_at=captured_at, created_at=now)
        .on_conflict_do_nothing(index_elements=["device_id", "started_at"])
    )
    event_id = (await db.execute(
        select(MotionEvent.id).where(MotionEvent.device_id == device.id,
                                     MotionEvent.started_at == captured_at)
    )).scalar_one()

    media = Media(
        id=media_id,
        device_id=device.id,
        event_id=event_id,
        kind=kind,
        status="ready" if kind == "photo" else "processing",
        captured_at=captured_at,
        path=rel,
        content_type=KINDS[kind]["content_type"],
        size_bytes=size,
        sha256=sha,
        fps=fps if kind == "video" else None,
    )
    db.add(media)
    try:
        await db.commit()
    except Exception:
        dest.unlink(missing_ok=True)
        raise

    if kind == "video":
        schedule_video(media_id)
    return {"id": media_id, "status": media.status, "duplicate": False}
