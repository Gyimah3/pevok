"""Puts the parts together into one web server."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request, Response, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.middleware.base import RequestResponseEndpoint

from pevok.ai.chosen import ChosenAI
from pevok.api.candidate import candidate_routes
from pevok.api.employer import employer_routes
from pevok.api.logo import logo_routes
from pevok.api.practice import practice_routes
from pevok.core.config import Settings
from pevok.db.engine import Sessions, make_engine
from pevok.db.tables import Interview
from pevok.interviews.follow_up import FollowUps
from pevok.interviews.privacy import delete_old
from pevok.interviews.run import REVIEW, handlers
from pevok.jobs.worker import Worker
from pevok.realtime.connection import Connection
from pevok.realtime.wake import Typing, Wake
from pevok.realtime.watching import Watching

HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}
log = logging.getLogger(__name__)

CLEAN_UP_EVERY = 3600
IDLE = timedelta(seconds=0.25)
LEASE = timedelta(seconds=15)
"""The longest a candidate waits for another worker if one dies while the AI is thinking."""


async def clean_up(sessions: Sessions) -> None:
    """Deletes interviews on their last day, until cancelled."""
    while True:
        try:
            await delete_old(sessions)
        except Exception as error:
            log.error("Could not delete old interviews: %s", type(error).__name__)
        await asyncio.sleep(CLEAN_UP_EVERY)


async def run_jobs(sessions: Sessions, follow_ups: FollowUps, tasks: int) -> None:
    """Runs saved jobs until cancelled. A slow AI call holds up only one of the tasks.

    Answers nobody waits for are read one at a time, so they never take a waiting person's place.
    """
    steps = handlers(sessions, follow_ups)
    reader = Worker(sessions, {REVIEW: steps.pop(REVIEW)}, lease=LEASE)
    worker = Worker(sessions, steps, lease=LEASE)
    async with asyncio.TaskGroup() as group:
        for _ in range(tasks):
            group.create_task(worker.run_forever(IDLE))
        if tasks:
            group.create_task(reader.run_forever(IDLE))
        group.create_task(clean_up(sessions))


def create_app(settings: Settings, follow_ups: FollowUps | None = None) -> FastAPI:
    engine = make_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    ai = ChosenAI(sessions, settings)
    follow_ups = follow_ups or ai
    wake, typing = Wake(), Typing()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        jobs = asyncio.create_task(run_jobs(sessions, follow_ups, settings.worker_tasks))
        yield
        jobs.cancel()
        await asyncio.gather(jobs, return_exceptions=True)
        await engine.dispose()

    app = FastAPI(title="Pevok", lifespan=lifespan, docs_url=None, redoc_url=None)

    app.include_router(candidate_routes(sessions, settings, ai))
    app.include_router(employer_routes(sessions, settings, ai))
    app.include_router(logo_routes(sessions))
    if settings.practice:
        app.include_router(practice_routes(sessions, settings))

    @app.exception_handler(RequestValidationError)
    async def not_understood(_: Request, __: Exception) -> JSONResponse:
        # The usual reply repeats what was sent, which may be a password.
        return JSONResponse({"detail": "bad_request"}, 422)

    @app.middleware("http")
    async def protect(request: Request, go_on: RequestResponseEndpoint) -> Response:
        response = await go_on(request)
        response.headers.update(HEADERS)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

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
        await Connection(ws, sessions, wake, typing, settings, ai.warm).run()

    @app.websocket("/watch")
    async def watch_connection(ws: WebSocket) -> None:
        await Watching(ws, sessions, wake, typing, settings).run()

    if settings.web_dir.is_dir():
        page = settings.web_dir / "index.html"

        if settings.practice:

            @app.get("/")
            @app.get("/practice")
            @app.get("/practice/{rest:path}")
            async def practice_pages() -> FileResponse:
                return FileResponse(page, headers={"Cache-Control": "no-cache"})
        else:

            @app.get("/")
            async def home() -> RedirectResponse:
                return RedirectResponse("/hire")

        @app.get("/interview")
        @app.get("/hire")
        @app.get("/hire/{rest:path}")
        async def pages() -> FileResponse:
            return FileResponse(page, headers={"Cache-Control": "no-cache"})

        app.mount("/assets", StaticFiles(directory=settings.web_dir / "assets"))

    return app
