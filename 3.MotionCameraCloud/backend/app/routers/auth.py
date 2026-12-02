"""Login, token refresh, logout, current user, password change."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..audit import audit, client_ip
from ..config import get_settings
from ..db import get_session
from ..deps import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    get_current_user,
    require_csrf,
)
from ..models import AuthSession, RefreshToken, User, utcnow
from ..ratelimit import limiter
from ..schemas import LoginIn, PasswordChangeIn, UserOut
from ..security import (
    burn_dummy_verify,
    create_access_token,
    hash_password,
    hash_token,
    new_csrf_token,
    new_refresh_token,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()

# Same message for every failure: never reveal whether a username exists or is locked
_LOGIN_FAILED = HTTPException(
    status.HTTP_401_UNAUTHORIZED,
    "Invalid username or password. Repeated failures lock the account for "
    f"{settings.lockout_minutes} minutes.",
)
_REFRESH_FAILED = HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")


# ---------- cookie helpers ----------
def _set_auth_cookies(response: Response, access: str, refresh: str) -> None:
    common = {"secure": settings.cookie_secure, "samesite": "strict"}
    refresh_age = settings.refresh_token_days * 86400
    response.set_cookie(ACCESS_COOKIE, access, httponly=True, path="/api",
                        max_age=settings.access_token_minutes * 60, **common)
    response.set_cookie(REFRESH_COOKIE, refresh, httponly=True, path="/api/auth",
                        max_age=refresh_age, **common)
    # Readable by the frontend's JS (that's the point); useless to other sites
    response.set_cookie(CSRF_COOKIE, new_csrf_token(), httponly=False, path="/",
                        max_age=refresh_age, **common)


def _clear_auth_cookies(response: Response) -> None:
    common = {"secure": settings.cookie_secure, "samesite": "strict"}
    response.delete_cookie(ACCESS_COOKIE, path="/api", httponly=True, **common)
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth", httponly=True, **common)
    response.delete_cookie(CSRF_COOKIE, path="/", **common)


async def _issue_refresh(db: AsyncSession, auth_session: AuthSession) -> str:
    raw = new_refresh_token()
    db.add(RefreshToken(
        session_id=auth_session.id,
        token_hash=hash_token(raw),
        expires_at=auth_session.expires_at,
    ))
    return raw


async def _revoke_all_sessions(db: AsyncSession, user_id) -> None:
    await db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


# ---------- endpoints ----------
@router.post("/login", response_model=UserOut)
@limiter.limit(settings.login_rate_limit)
async def login(
    request: Request,
    response: Response,
    body: LoginIn,
    db: AsyncSession = Depends(get_session),
):
    ip = client_ip(request)
    now = utcnow()
    user = (await db.execute(
        select(User).where(User.username == body.username.lower())
    )).scalar_one_or_none()

    if user is None:
        burn_dummy_verify(body.password)           # equal timing for unknown users
        audit(db, "login_failed", ip=ip, detail="unknown username")
        await db.commit()
        raise _LOGIN_FAILED

    if user.locked_until and user.locked_until > now:
        burn_dummy_verify(body.password)
        audit(db, "login_blocked_locked", user_id=user.id, ip=ip)
        await db.commit()
        raise _LOGIN_FAILED

    valid, upgraded_hash = verify_password(body.password, user.password_hash)

    if not valid:
        user.failed_logins += 1
        audit(db, "login_failed", user_id=user.id, ip=ip, detail="bad password")
        if user.failed_logins >= settings.login_max_attempts:
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
            user.failed_logins = 0
            audit(db, "account_locked", user_id=user.id, ip=ip)
        await db.commit()
        raise _LOGIN_FAILED

    if not user.is_active:
        audit(db, "login_blocked_inactive", user_id=user.id, ip=ip)
        await db.commit()
        raise _LOGIN_FAILED

    if upgraded_hash:
        user.password_hash = upgraded_hash
    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now

    auth_session = AuthSession(
        user_id=user.id,
        expires_at=now + timedelta(days=settings.refresh_token_days),
        ip=ip,
        user_agent=(request.headers.get("user-agent") or "")[:255] or None,
    )
    db.add(auth_session)
    await db.flush()                                 # assigns auth_session.id
    refresh = await _issue_refresh(db, auth_session)
    access = create_access_token(user.id, auth_session.id)
    audit(db, "login_success", user_id=user.id, ip=ip)
    await db.commit()

    _set_auth_cookies(response, access, refresh)
    return user


@router.post("/refresh", status_code=status.HTTP_204_NO_CONTENT,
             dependencies=[Depends(require_csrf)])
@limiter.limit("30/minute")
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_session),
):
    """Swap a refresh token for a new access + refresh token (rotation).
    A refresh token can be used once; re-use means it was stolen, so the
    whole session is revoked."""
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise _REFRESH_FAILED

    token = (await db.execute(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw))
        .with_for_update()                           # blocks double-spend races
    )).scalar_one_or_none()
    if token is None:
        raise _REFRESH_FAILED

    auth_session = await db.get(AuthSession, token.session_id)
    user = await db.get(User, auth_session.user_id)
    now = utcnow()
    ip = client_ip(request)

    if token.used_at is not None:
        if auth_session.revoked_at is None:
            auth_session.revoked_at = now
        audit(db, "refresh_token_reuse", user_id=user.id, ip=ip,
              detail="session revoked")
        await db.commit()
        raise _REFRESH_FAILED

    if (token.expires_at <= now or auth_session.revoked_at is not None
            or auth_session.expires_at <= now or not user.is_active):
        raise _REFRESH_FAILED

    token.used_at = now
    new_refresh = await _issue_refresh(db, auth_session)
    access = create_access_token(user.id, auth_session.id)
    await db.commit()

    _set_auth_cookies(response, access, new_refresh)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT,
             dependencies=[Depends(require_csrf)])
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_session),
):
    """Revokes this browser's session. Works even if the access token expired."""
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        token = (await db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw))
        )).scalar_one_or_none()
        if token is not None:
            auth_session = await db.get(AuthSession, token.session_id)
            if auth_session.revoked_at is None:
                auth_session.revoked_at = utcnow()
            audit(db, "logout", user_id=auth_session.user_id, ip=client_ip(request))
            await db.commit()
    _clear_auth_cookies(response)


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT,
             dependencies=[Depends(require_csrf)])
@limiter.limit("5/minute")
async def change_password(
    request: Request,
    response: Response,
    body: PasswordChangeIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """Changes the password and logs out ALL sessions (including this one)."""
    valid, _ = verify_password(body.current_password, user.password_hash)
    if not valid:
        audit(db, "password_change_failed", user_id=user.id, ip=client_ip(request))
        await db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    if user.username in body.new_password.lower():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Password must not contain the username")

    user.password_hash = hash_password(body.new_password)
    await _revoke_all_sessions(db, user.id)
    audit(db, "password_changed", user_id=user.id, ip=client_ip(request))
    await db.commit()
    _clear_auth_cookies(response)
