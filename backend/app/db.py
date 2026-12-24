"""Database engine and session helpers."""

from typing import Any

from sqlalchemy import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

SessionFactory = async_sessionmaker[AsyncSession]


def normalize_database_url(raw_url: str) -> URL:
    """Turn a standard Postgres URL into one the asyncpg driver accepts.

    Hosted providers such as Neon hand out libpq-style URLs whose `sslmode` and
    `channel_binding` parameters asyncpg does not understand.
    """
    url = make_url(raw_url)
    if url.get_backend_name() not in {"postgresql", "postgres"}:
        raise ValueError("DATABASE_URL must be a PostgreSQL URL")

    query = dict(url.query)
    sslmode = query.pop("sslmode", None)
    query.pop("channel_binding", None)
    if sslmode is not None:
        query.setdefault("ssl", sslmode)
    return url.set(drivername="postgresql+asyncpg", query=query)


def connect_args_for(url: URL) -> dict[str, Any]:
    """Disable prepared statement caching behind a transaction-mode pooler."""
    if url.host and "-pooler" in url.host:
        return {"statement_cache_size": 0, "prepared_statement_cache_size": 0}
    return {}


def create_engine(raw_url: str) -> AsyncEngine:
    url = normalize_database_url(raw_url)
    return create_async_engine(
        url,
        connect_args=connect_args_for(url),
        # Free hosted databases drop idle connections, so check before use.
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
    )


def create_session_factory(engine: AsyncEngine) -> SessionFactory:
    return async_sessionmaker(engine, expire_on_commit=False)
