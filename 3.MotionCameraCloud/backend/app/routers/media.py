"""Endpoints the web app calls to browse, view and delete media."""
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..audit import audit, client_ip
from ..db import get_session
from ..deps import get_current_user, require_admin, require_csrf
from ..media_store import absolute
from ..models import Device, Media, MotionEvent, User
from ..schemas import MediaOut, MediaPage, MediaSummary

router = APIRouter(prefix="/api/media", tags=["media"],
                   dependencies=[Depends(get_current_user)])

_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Media not found")


def _file_url(media_id: uuid.UUID) -> str:
    return f"/api/media/{media_id}/file"


@router.get("", response_model=MediaPage)
async def list_media(
    kind: Literal["photo", "video"] | None = None,
    before: datetime | None = None,
    limit: int = Query(24, ge=1, le=100),
    db: AsyncSession = Depends(get_session),
):
    q = (select(Media, Device.name)
         .join(Device, Device.id == Media.device_id)
         .order_by(Media.captured_at.desc(), Media.id.desc())
         .limit(limit + 1))
    if kind:
        q = q.where(Media.kind == kind)
    if before:
        q = q.where(Media.captured_at < before)
    rows = (await db.execute(q)).all()

    has_more = len(rows) > limit
    rows = rows[:limit]

    # Videos use their event's photo as a poster image (one extra query)
    event_ids = [m.event_id for m, _ in rows if m.kind == "video"]
    posters: dict[uuid.UUID, uuid.UUID] = {}
    if event_ids:
        for photo_id, event_id in (await db.execute(
            select(Media.id, Media.event_id)
            .where(Media.event_id.in_(event_ids), Media.kind == "photo",
                   Media.status == "ready")
        )).all():
            posters[event_id] = photo_id

    items = [
        MediaOut(
            id=m.id, kind=m.kind, status=m.status, captured_at=m.captured_at,
            size_bytes=m.size_bytes, duration_seconds=m.duration_seconds,
            device_name=device_name, event_id=m.event_id, url=_file_url(m.id),
            poster_url=_file_url(posters[m.event_id]) if m.event_id in posters else None,
        )
        for m, device_name in rows
    ]
    return MediaPage(items=items, next_before=rows[-1][0].captured_at if has_more else None)


@router.get("/summary", response_model=MediaSummary)
async def summary(db: AsyncSession = Depends(get_session)):
    counts = dict((await db.execute(
        select(Media.kind, func.count()).where(Media.status == "ready").group_by(Media.kind)
    )).all())
    last = (await db.execute(select(func.max(MotionEvent.started_at)))).scalar()
    return MediaSummary(photos=counts.get("photo", 0), videos=counts.get("video", 0),
                        last_event_at=last)


@router.get("/{media_id}/file")
async def media_file(
    media_id: uuid.UUID,
    download: bool = False,
    db: AsyncSession = Depends(get_session),
):
    """Serves the file to signed-in users only. Supports Range requests (video seeking)."""
    media = await db.get(Media, media_id)
    if media is None or media.status != "ready":
        raise _NOT_FOUND
    try:
        path = absolute(media.path)
    except ValueError:
        raise _NOT_FOUND
    if not path.is_file():
        raise _NOT_FOUND

    filename = f"motioncam_{media.captured_at:%Y%m%d_%H%M%S}{path.suffix}"
    return FileResponse(
        path,
        media_type=media.content_type,            # from our DB, never guessed
        filename=filename,
        content_disposition_type="attachment" if download else "inline",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.delete("/{media_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(require_csrf)])
async def delete_media(
    request: Request,
    media_id: uuid.UUID,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_session),
):
    media = await db.get(Media, media_id)
    if media is None:
        raise _NOT_FOUND
    event_id, kind, when = media.event_id, media.kind, media.captured_at
    try:
        absolute(media.path).unlink(missing_ok=True)
    except ValueError:
        pass
    await db.delete(media)
    await db.flush()

    # Remove the event once nothing is left in it
    remaining = (await db.execute(
        select(func.count()).select_from(Media).where(Media.event_id == event_id)
    )).scalar()
    if remaining == 0:
        event = await db.get(MotionEvent, event_id)
        if event:
            await db.delete(event)

    audit(db, "media_deleted", user_id=admin.id, ip=client_ip(request),
          detail=f"{kind} {when:%Y-%m-%d %H:%M:%S}")
    await db.commit()
