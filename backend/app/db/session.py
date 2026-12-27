"""Async SQLAlchemy 2.0 engine, session factory, and health check."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages async PostgreSQL engine and session lifecycle."""

    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self._engine: AsyncEngine | None = None
        self._session_factory: async_sessionmaker[AsyncSession] | None = None

    @property
    def engine(self) -> AsyncEngine:
        if self._engine is None:
            raise RuntimeError("Database engine is not initialized.")
        return self._engine

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        if self._session_factory is None:
            raise RuntimeError("Database session factory is not initialized.")
        return self._session_factory

    def init(self) -> None:
        if self._engine is not None:
            return
        connect_kwargs: dict[str, object] = {"pool_pre_ping": True}
        if not self.database_url.startswith("sqlite"):
            connect_kwargs["pool_size"] = 10
            connect_kwargs["max_overflow"] = 10
        self._engine = create_async_engine(self.database_url, **connect_kwargs)
        self._session_factory = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    async def dispose(self) -> None:
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._session_factory = None

    async def check_health(self) -> bool:
        if self._engine is None:
            return False
        try:
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except Exception as exc:
            logger.warning(
                "Database health check failed",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )
            return False

    async def get_session(self) -> AsyncIterator[AsyncSession]:
        """Yield an async session with rollback on unhandled exceptions."""
        async with self.session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise
