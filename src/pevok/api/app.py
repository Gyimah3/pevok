"""Puts the parts together into one web server."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response, WebSocket
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from pevok.core.config import Settings
from pevok.db.engine import make_engine
from pevok.db.tables import Interview
from pevok.realtime.connection import Connection
from pevok.realtime.wake import Wake


def create_app(settings: Settings) -> FastAPI:
    engine = make_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    wake = Wake()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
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
