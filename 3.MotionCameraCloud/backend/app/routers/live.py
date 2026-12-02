"""Live view for signed-in users (MJPEG relayed from the camera)."""
import time
import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from ..audit import audit, client_ip
from ..db import SessionLocal
from ..deps import get_current_user
from ..live import channel
from ..models import AuthSession, User, utcnow

router = APIRouter(prefix="/api/live", tags=["live"])

MAX_STREAM_SECONDS = 15 * 60   # the page reconnects before this
RECHECK_SECONDS = 60           # re-verify the login while streaming


async def _still_signed_in(user_id: uuid.UUID, session_id: uuid.UUID) -> bool:
    """Logout, password change or deactivation also cuts off an open stream."""
    async with SessionLocal() as db:
        row = (await db.execute(
            select(User.is_active, AuthSession.revoked_at, AuthSession.expires_at)
            .join(AuthSession, AuthSession.user_id == User.id)
            .where(User.id == user_id, AuthSession.id == session_id)
        )).first()
    return bool(row and row.is_active and row.revoked_at is None and row.expires_at > utcnow())


@router.get("/status")
async def live_status(_: User = Depends(get_current_user)):
    return {
        "camera_connected": channel.camera_connected,
        "streaming": channel.streaming,
        "device": channel.device_name,
        "viewers": channel.viewers,
    }


@router.get("/stream.mjpg")
async def live_stream(request: Request, user: User = Depends(get_current_user)):
    user_id, session_id = user.id, request.state.session_id
    ip = client_ip(request)

    async def frames():
        channel.viewer_joined()
        async with SessionLocal() as db:
            audit(db, "live_view_started", user_id=user_id, ip=ip)
            await db.commit()
        started = last_check = time.monotonic()
        try:
            while True:
                now = time.monotonic()
                if now - started > MAX_STREAM_SECONDS or await request.is_disconnected():
                    break
                if now - last_check > RECHECK_SECONDS:
                    if not await _still_signed_in(user_id, session_id):
                        break
                    last_check = now
                frame = await channel.next_frame(timeout=5)
                if frame is None:
                    continue
                yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                       + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n")
        finally:
            channel.viewer_left()

    return StreamingResponse(
        frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
