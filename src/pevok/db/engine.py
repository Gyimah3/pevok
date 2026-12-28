from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

Sessions = async_sessionmaker[AsyncSession]


def make_engine(url: str) -> AsyncEngine:
    # hide_parameters keeps candidates' words out of error messages and logs.
    return create_async_engine(url, pool_pre_ping=True, hide_parameters=True)
