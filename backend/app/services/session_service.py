"""Tenant- and user-isolated session lifecycle service (Phase 1)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, GoneError, NotFoundError
from app.models.privacy_session import PrivacySession, SessionStatus
from app.models.user import User, UserStatus


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


async def get_or_create_tenant_user(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    external_user_ref: str,
) -> User:
    """Resolve or create a tenant-scoped application subject reference."""
    stmt = select(User).where(
        User.tenant_id == tenant_id,
        User.external_user_ref == external_user_ref,
    )
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        return existing

    user = User(
        tenant_id=tenant_id,
        external_user_ref=external_user_ref,
        status=UserStatus.ACTIVE.value,
    )
    try:
        async with db.begin_nested():
            db.add(user)
            await db.flush()
        return user
    except IntegrityError:
        resolved = (await db.execute(stmt)).scalar_one_or_none()
        if resolved is None:
            raise
        return resolved


async def create_session(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    external_user_ref: str,
    ttl_seconds: int,
    external_session_ref: str | None = None,
) -> tuple[PrivacySession, User]:
    """Create a bounded session owned by an authenticated tenant and user."""
    user = await get_or_create_tenant_user(
        db,
        tenant_id=tenant_id,
        external_user_ref=external_user_ref,
    )
    if user.status != UserStatus.ACTIVE.value:
        raise ConflictError("User account cannot start new sessions.")

    now = datetime.now(UTC)
    session_obj = PrivacySession(
        tenant_id=tenant_id,
        user_id=user.id,
        external_session_ref=external_session_ref,
        status=SessionStatus.ACTIVE.value,
        created_at=now,
        updated_at=now,
        expires_at=now + timedelta(seconds=ttl_seconds),
    )
    db.add(session_obj)
    await db.commit()
    await db.refresh(session_obj)
    return session_obj, user


async def get_owned_session(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    session_id: uuid.UUID,
    external_user_ref: str | None = None,
    require_active: bool = False,
) -> tuple[PrivacySession, User]:
    """Fetch a session strictly enforcing tenant (and optional user) ownership.

    Returns a generic NotFoundError on cross-tenant or cross-user mismatches
    so callers cannot enumerate whether another tenant's session exists.
    """
    stmt = (
        select(PrivacySession, User)
        .join(
            User,
            (User.tenant_id == PrivacySession.tenant_id) & (User.id == PrivacySession.user_id),
        )
        .where(
            PrivacySession.tenant_id == tenant_id,
            PrivacySession.id == session_id,
        )
    )
    if external_user_ref is not None:
        stmt = stmt.where(User.external_user_ref == external_user_ref)

    row = (await db.execute(stmt)).first()
    if row is None:
        raise NotFoundError("Session not found.")

    session_obj, user = row
    now = datetime.now(UTC)
    if session_obj.status == SessionStatus.ACTIVE.value and _as_utc(session_obj.expires_at) <= now:
        session_obj.status = SessionStatus.EXPIRED.value
        session_obj.updated_at = now
        await db.commit()
        await db.refresh(session_obj)

    if require_active:
        if session_obj.status == SessionStatus.EXPIRED.value:
            raise GoneError("Session has expired.")
        if session_obj.status != SessionStatus.ACTIVE.value:
            raise ConflictError("Session is not active.")

    return session_obj, user


async def close_session(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    session_id: uuid.UUID,
    external_user_ref: str | None = None,
) -> PrivacySession:
    """Close an owned session idempotently."""
    session_obj, _ = await get_owned_session(
        db,
        tenant_id=tenant_id,
        session_id=session_id,
        external_user_ref=external_user_ref,
        require_active=False,
    )
    if session_obj.status in (SessionStatus.CLOSED.value, SessionStatus.ERASED.value):
        return session_obj

    now = datetime.now(UTC)
    session_obj.status = SessionStatus.CLOSED.value
    session_obj.closed_at = now
    session_obj.updated_at = now
    await db.commit()
    await db.refresh(session_obj)
    return session_obj
