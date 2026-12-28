"""Puts the parts together into one web server."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Response, WebSocket
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from pevok.core.config import Settings
from pevok.db.engine import Sessions, make_engine
from pevok.db.tables import Interview
from pevok.interviews.follow_up import FollowUps, ModelFollowUps
from pevok.interviews.run import handlers
from pevok.jobs.worker import Worker
from pevok.providers.chat import open_model
from pevok.realtime.connection import Connection
from pevok.realtime.wake import Wake

IDLE = timedelta(seconds=0.25)
LEASE = timedelta(seconds=15)
"""The longest a candidate waits for another worker if one dies while the AI is thinking."""


def open_follow_ups(settings: Settings) -> FollowUps | None:
    return ModelFollowUps(open_model(settings.model)) if settings.model else None


async def run_jobs(sessions: Sessions, follow_ups: FollowUps | None, tasks: int) -> None:
    """Runs saved jobs until cancelled. A slow AI call holds up only one of the tasks."""
    worker = Worker(sessions, handlers(sessions, follow_ups), lease=LEASE)
    async with asyncio.TaskGroup() as group:
        for _ in range(tasks):
            group.create_task(worker.run_forever(IDLE))


def create_app(settings: Settings, follow_ups: FollowUps | None = None) -> FastAPI:
    engine = make_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    wake = Wake()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        jobs = asyncio.create_task(run_jobs(sessions, follow_ups, settings.worker_tasks))
        yield
        jobs.cancel()
        await asyncio.gather(jobs, return_exceptions=True)
        await engine.dispose()

    app = FastAPI(title="Pevok", lifespan=lifespan)

    @app.get("/health/live")
    async def live() -> dict[str, str]:
        return {"status": "live"}

    @app.get("/health/ready")
    async def ready(response: Response) -> dict[str, str]:
        try:
            async with sessions() as db:
                await db.execute(select(Interview.id).limit(1))
        except (SQLAlchemyError, OSError):
            response.status_code = 503
            return {"status": "database not ready"}
        return {"status": "ready"}

    @app.websocket("/live")
    async def live_connection(ws: WebSocket) -> None:
        await Connection(ws, sessions, wake, settings).run()

    return app
