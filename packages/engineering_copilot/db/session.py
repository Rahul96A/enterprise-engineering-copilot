from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker

from engineering_copilot.config import get_settings

_async_engine = None
_sync_engine = None
async_session_factory: async_sessionmaker[AsyncSession] | None = None
sync_session_factory: sessionmaker[Session] | None = None


def get_async_session_factory() -> async_sessionmaker[AsyncSession]:
    get_async_engine()
    assert async_session_factory is not None
    return async_session_factory


def get_sync_session_factory() -> sessionmaker[Session]:
    get_sync_engine()
    assert sync_session_factory is not None
    return sync_session_factory


def get_async_engine():
    global _async_engine, async_session_factory
    if _async_engine is None:
        settings = get_settings()
        kwargs: dict[str, Any] = {"pool_pre_ping": True, "echo": False}
        if settings.database_url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        else:
            kwargs["pool_size"] = settings.database_pool_size
            kwargs["max_overflow"] = settings.database_max_overflow
        _async_engine = create_async_engine(settings.database_url, **kwargs)
        async_session_factory = async_sessionmaker(
            _async_engine, expire_on_commit=False, autoflush=False
        )
    return _async_engine


def get_sync_engine():
    global _sync_engine, sync_session_factory
    if _sync_engine is None:
        settings = get_settings()
        kwargs: dict[str, Any] = {"pool_pre_ping": True, "echo": False}
        if settings.database_url_sync.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        _sync_engine = create_engine(settings.database_url_sync, **kwargs)

        @event.listens_for(_sync_engine, "connect")
        def _sqlite_fts(dbapi_conn, _rec) -> None:  # type: ignore[no-untyped-def]
            try:
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()
            except Exception:
                pass

        sync_session_factory = sessionmaker(_sync_engine, expire_on_commit=False, autoflush=False)
    return _sync_engine


async def get_async_session() -> AsyncIterator[AsyncSession]:
    get_async_engine()
    assert async_session_factory is not None
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_sync_session() -> Iterator[Session]:
    get_sync_engine()
    assert sync_session_factory is not None
    session = sync_session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def reset_engines() -> None:
    global _async_engine, _sync_engine, async_session_factory, sync_session_factory
    _async_engine = None
    _sync_engine = None
    async_session_factory = None
    sync_session_factory = None
