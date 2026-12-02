"""Audit trail of security-relevant events (logins, user changes, deletions)."""
import uuid

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from .models import AuditLog


def client_ip(request: Request) -> str | None:
    # Uvicorn's --proxy-headers sets this from X-Forwarded-For only for trusted proxies
    return request.client.host if request.client else None


def audit(
    db: AsyncSession,
    action: str,
    *,
    user_id: uuid.UUID | None = None,
    ip: str | None = None,
    detail: str | None = None,
) -> None:
    """Adds an entry to the current transaction (committed by the caller)."""
    db.add(AuditLog(
        action=action,
        user_id=user_id,
        ip=ip,
        detail=detail[:255] if detail else None,
    ))
