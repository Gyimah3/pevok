import asyncio
import os
from collections.abc import AsyncIterator, Awaitable
from pathlib import Path
from typing import Protocol

import pytest
import pytest_asyncio
import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from pevok.api.app import create_app
from pevok.core.config import Settings
from pevok.db.engine import Sessions, make_engine
from pevok.db.tables import Base
from pevok.interviews.follow_up import FollowUps

ROOT = Path(__file__).parents[2]


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("PEVOK_TEST_DATABASE_URL")
    if not url:
        pytest.fail("These tests need a database. Run them with: make test")
    if not url.rsplit("/", 1)[-1].endswith("_test"):
        pytest.fail("Tests erase their database, so its name must end in _test")
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["url"] = url
    command.upgrade(config, "head")
    return url


@pytest.fixture
def settings(database_url: str) -> Settings:
    return Settings(
        database_url=database_url,
        secret_key="only-for-tests-" * 3,
        allowed_origins=["http://localhost:3000"],
        hello_seconds=0.5,
        poll_seconds=0.2,
        worker_tasks=2,
    )


@pytest_asyncio.fixture
async def sessions(settings: Settings) -> AsyncIterator[Sessions]:
    engine = make_engine(settings.database_url)
    async with engine.begin() as db:
        names = ", ".join(t.name for t in Base.metadata.sorted_tables)
        await db.execute(text(f"TRUNCATE {names} CASCADE"))
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


class StartServer(Protocol):
    def __call__(self, follow_ups: FollowUps | None = None) -> Awaitable[str]: ...


@pytest_asyncio.fixture
async def start_server(settings: Settings, sessions: Sessions) -> AsyncIterator[StartServer]:
    """Starts a real server on a free port. Call it twice to get two servers."""
    running: list[tuple[uvicorn.Server, asyncio.Task[None]]] = []

    async def start(follow_ups: FollowUps | None = None) -> str:
        config = uvicorn.Config(
            create_app(settings, follow_ups), host="127.0.0.1", port=0, log_level="warning"
        )
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve())
        running.append((server, task))
        async with asyncio.timeout(10):
            while not server.started:
                if task.done():
                    task.result()
                    raise RuntimeError("The server stopped early")
                await asyncio.sleep(0.01)
        return f"127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"

    yield start
    for server, _ in running:
        server.should_exit = True
    async with asyncio.timeout(15):
        await asyncio.gather(*(task for _, task in running))
