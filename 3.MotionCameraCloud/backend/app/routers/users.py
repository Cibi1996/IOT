"""User management (admins only). There is no public sign-up."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..audit import audit, client_ip
from ..db import get_session
from ..deps import require_admin, require_csrf
from ..models import AuthSession, User, utcnow
from ..schemas import UserCreateIn, UserOut, UserUpdateIn
from ..security import hash_password

router = APIRouter(prefix="/api/users", tags=["users"],
                   dependencies=[Depends(require_admin)])


async def _get_user_or_404(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user


async def _revoke_sessions(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


@router.get("", response_model=list[UserOut])
async def list_users(db: AsyncSession = Depends(get_session)):
    return (await db.execute(select(User).order_by(User.created_at))).scalars().all()


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_csrf)])
async def create_user(
    request: Request,
    body: UserCreateIn,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_session),
):
    username = body.username.lower()
    exists = (await db.execute(select(User.id).where(User.username == username))).first()
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken")

    user = User(username=username, password_hash=hash_password(body.password), role=body.role)
    db.add(user)
    await db.flush()
    audit(db, "user_created", user_id=admin.id, ip=client_ip(request),
          detail=f"{username} ({body.role})")
    await db.commit()
    return user


@router.patch("/{user_id}", response_model=UserOut, dependencies=[Depends(require_csrf)])
async def update_user(
    request: Request,
    user_id: uuid.UUID,
    body: UserUpdateIn,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_session),
):
    user = await _get_user_or_404(db, user_id)
    is_self = user.id == admin.id
    changes = []

    if body.role is not None and body.role != user.role:
        if is_self:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot change your own role")
        user.role = body.role
        changes.append(f"role={body.role}")

    if body.is_active is not None and body.is_active != user.is_active:
        if is_self:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate yourself")
        user.is_active = body.is_active
        changes.append(f"active={body.is_active}")
        if not body.is_active:
            await _revoke_sessions(db, user.id)

    if body.password is not None:
        if user.username in body.password.lower():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Password must not contain the username")
        user.password_hash = hash_password(body.password)
        user.failed_logins = 0
        user.locked_until = None
        await _revoke_sessions(db, user.id)
        changes.append("password reset")

    if body.unlock and (user.locked_until or user.failed_logins):
        user.failed_logins = 0
        user.locked_until = None
        changes.append("unlocked")

    if changes:
        audit(db, "user_updated", user_id=admin.id, ip=client_ip(request),
              detail=f"{user.username}: {', '.join(changes)}")
        await db.commit()
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(require_csrf)])
async def delete_user(
    request: Request,
    user_id: uuid.UUID,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_session),
):
    user = await _get_user_or_404(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot delete yourself")
    username = user.username
    await db.delete(user)
    audit(db, "user_deleted", user_id=admin.id, ip=client_ip(request), detail=username)
    await db.commit()
