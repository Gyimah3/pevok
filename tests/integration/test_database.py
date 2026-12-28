import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pevok.db.engine import make_engine
from pevok.interviews.access import new_interview
from pevok.interviews.company import Choices, choose
from tests.integration.conftest import ROOT
from tests.integration.helpers import plan


def migrations(database_url: str) -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["url"] = database_url
    return config


def test_migrations_match_the_tables(database_url: str) -> None:
    command.check(migrations(database_url))


def test_undoing_the_ai_migration_leaves_what_the_older_version_can_read(
    database_url: str,
) -> None:
    """The older version stops at a setting it does not know."""

    async def with_db(work: Callable[[AsyncSession], Awaitable[Any]]) -> Any:
        engine = make_engine(database_url)
        async with async_sessionmaker(engine).begin() as db:
            found = await work(db)
        await engine.dispose()
        return found

    async def fill(db: AsyncSession) -> None:
        await db.execute(text("TRUNCATE company_setting, interview CASCADE"))
        await new_interview(db, plan({}), timedelta(hours=1), "sam@example.com")
        await db.execute(text("UPDATE interview SET agreed_ai = '{openai,google_genai}'"))
        chosen = {"model": "openai:x", "minutes": 45, "backup": "openai:y", "month_tokens": 5000}
        await choose(db, Choices.model_validate(chosen), "boss@example.com")

    def read(what: str) -> Any:
        return asyncio.run(with_db(lambda db: db.scalar(text(f"SELECT {what}"))))

    asyncio.run(with_db(fill))
    config = migrations(database_url)
    try:
        command.downgrade(config, "ef0a94bcd30b")
        assert read("chosen FROM company_setting") == {"model": "openai:x", "minutes": 45}
        assert read("agreed_ai FROM interview") == "openai"
    finally:
        command.upgrade(config, "head")
    assert read("chosen FROM company_setting") == {"model": "openai:x", "minutes": 45}
    assert read("agreed_ai FROM interview") == ["openai"]
