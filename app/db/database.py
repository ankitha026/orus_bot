from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


# ─── Async Engine ─────────────────────────────────────────────────────────────
#
# pool_size: number of persistent connections kept open in the pool.
#   Each uvicorn worker gets its own pool. With 4 workers and pool_size=10,
#   you have up to 40 persistent connections to PostgreSQL.
#
# max_overflow: extra connections allowed when pool is exhausted.
#   These are created on demand and closed when released back to pool.
#   Set to 0 in production to enforce a hard cap.
#
# pool_pre_ping: before handing a connection to a session, send "SELECT 1"
#   to verify it's still alive. Prevents OperationalError on stale connections.
#
# pool_recycle: force-replace connections older than N seconds.
#   Prevents issues with PostgreSQL's idle connection timeouts.
#
# pool_timeout: raise TimeoutError if no connection available within N seconds.
#   Without this, requests hang indefinitely when pool is exhausted.
#
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,

    # Connection pool settings
    pool_size=10,
    max_overflow=20,
    pool_timeout=30,

    # Connection health
    pool_pre_ping=True,
    pool_recycle=1800,     
)


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


# ─── ORM Base ─────────────────────────────────────────────────────────────────

class Base(DeclarativeBase):
    pass


# ─── Dependency Injection ─────────────────────────────────────────────────────

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()

        except Exception:
            await session.rollback()
            raise


async def init_db():
    if settings.ENVIRONMENT == "development":
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)