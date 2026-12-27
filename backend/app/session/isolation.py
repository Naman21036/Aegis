"""Shared session isolation and lifecycle verification helpers."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.privacy_session import PrivacySession
from app.models.user import User
from app.services.session_service import get_owned_session


async def require_active_owned_session(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    session_id: uuid.UUID,
    external_user_ref: str | None = None,
) -> tuple[PrivacySession, User]:
    """Verify tenant, optional user, active status, and non-expiry."""
    return await get_owned_session(
        db,
        tenant_id=tenant_id,
        session_id=session_id,
        external_user_ref=external_user_ref,
        require_active=True,
    )
