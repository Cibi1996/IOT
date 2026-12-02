"""Reusable request dependencies: current user, admin check, CSRF check."""
import secrets
import uuid

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import get_session
from .models import AuthSession, Device, User, utcnow
from .security import decode_access_token, hash_token

ACCESS_COOKIE = "mc_access"
REFRESH_COOKIE = "mc_refresh"
CSRF_COOKIE = "mc_csrf"
CSRF_HEADER = "X-CSRF-Token"

_UNAUTHORIZED = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")


async def get_current_user(
    request: Request, db: AsyncSession = Depends(get_session)
) -> User:
    """Valid access cookie + live session + active user, checked on EVERY request,
    so logout, password change and deactivation take effect immediately."""
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise _UNAUTHORIZED
    try:
        claims = decode_access_token(token)
        user_id = uuid.UUID(claims["sub"])
        session_id = uuid.UUID(claims["sid"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise _UNAUTHORIZED

    row = (await db.execute(
        select(User, AuthSession)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(User.id == user_id, AuthSession.id == session_id)
    )).first()
    if row is None:
        raise _UNAUTHORIZED

    user, auth_session = row
    if (not user.is_active
            or auth_session.revoked_at is not None
            or auth_session.expires_at <= utcnow()):
        raise _UNAUTHORIZED

    request.state.session_id = session_id
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access required")
    return user


DEVICE_KEY_HEADER = "X-Device-Key"
_BAD_DEVICE = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid device key")


async def get_current_device(
    request: Request, db: AsyncSession = Depends(get_session)
) -> Device:
    """Camera authentication: API key header (never cookies, so no CSRF risk)."""
    key = request.headers.get(DEVICE_KEY_HEADER)
    if not key or len(key) > 128:
        raise _BAD_DEVICE
    device = (await db.execute(
        select(Device).where(Device.key_hash == hash_token(key))
    )).scalar_one_or_none()
    if device is None or not device.is_active:
        raise _BAD_DEVICE
    device.last_seen_at = utcnow()
    return device


async def require_csrf(request: Request) -> None:
    """Double-submit check: the header must match the CSRF cookie.
    Another site can make the browser send cookies, but cannot read them
    to copy the value into a header."""
    cookie = request.cookies.get(CSRF_COOKIE)
    header = request.headers.get(CSRF_HEADER)
    if not cookie or not header or not secrets.compare_digest(cookie, header):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF check failed")
