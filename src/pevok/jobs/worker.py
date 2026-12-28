"""Runs saved jobs. If a worker dies, another one takes over its job.

A job can therefore run more than once. Every handler must be safe to repeat.
"""

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update

from pevok.db.engine import Sessions
from pevok.db.tables import Job

log = logging.getLogger(__name__)

Handler = Callable[[dict[str, Any]], Awaitable[None]]


class Worker:
    def __init__(
        self,
        sessions: Sessions,
        handlers: Mapping[str, Handler],
        *,
        lease: timedelta = timedelta(seconds=60),
        retry_after: timedelta = timedelta(seconds=5),
        max_attempts: int = 5,
    ) -> None:
        self._sessions = sessions
        self._handlers = handlers
        self._lease = lease
        self._retry_after = retry_after
        self._max_attempts = max_attempts

    async def run_forever(self, idle: timedelta = timedelta(seconds=1)) -> None:
        while True:
            try:
                worked = await self.run_one()
            except Exception:
                log.exception("Worker could not reach its jobs")
                worked = False
            if not worked:
                await asyncio.sleep(idle.total_seconds())

    async def run_one(self) -> bool:
        """Runs one job if there is one. Returns whether it did."""
        job = await self._take()
        if job is None:
            return False
        work = asyncio.ensure_future(self._handlers[job.kind](job.data))
        lease = asyncio.create_task(self._keep_lease(job.id, job.attempts))
        try:
            await asyncio.wait([work, lease], return_when=asyncio.FIRST_COMPLETED)
            if not work.done():
                log.warning("Job %s was taken over by another worker", job.id)
                return True
            error = work.exception()
        finally:
            for task in (work, lease):
                task.cancel()
            await asyncio.gather(work, lease, return_exceptions=True)
        if error is None:
            await self._finish(job, status="done", last_error=None)
        else:
            await self._failed(job, error)
        return True

    async def _take(self) -> Job | None:
        async with self._sessions.begin() as db:
            while True:
                job = await db.scalar(
                    select(Job)
                    .where(
                        Job.kind.in_(self._handlers),
                        Job.status.in_(["queued", "running"]),
                        Job.ready_at <= func.now(),
                    )
                    .order_by(Job.ready_at)
                    .limit(1)
                    .with_for_update(skip_locked=True)
                )
                if job is None:
                    return None
                if job.attempts >= self._max_attempts:
                    # Its workers kept dying, so stop it from taking down more of them.
                    job.status, job.last_error = "dead", "WorkerLost"
                    await db.flush()
                    continue
                job.status = "running"
                job.attempts += 1
                job.ready_at = func.now() + self._lease
                await db.flush()
                await db.refresh(job)
                return job

    async def _keep_lease(self, job_id: UUID, attempt: int) -> None:
        """Returns when the job no longer belongs to this worker."""
        while True:
            await asyncio.sleep(self._lease.total_seconds() / 3)
            try:
                if not await self._change(job_id, attempt, ready_at=func.now() + self._lease):
                    return
            except Exception:
                log.exception("Could not extend job %s, trying again", job_id)

    async def _failed(self, job: Job, error: BaseException) -> None:
        # Only the type is stored: the message could hold a candidate's words.
        name = type(error).__name__
        if job.attempts >= self._max_attempts:
            log.error("Job %s set aside after %s attempts: %s", job.id, job.attempts, name)
            await self._finish(job, status="dead", last_error=name)
            return
        wait = self._retry_after * 2 ** (job.attempts - 1) * random.uniform(0.5, 1.5)  # noqa: S311
        await self._finish(job, status="queued", last_error=name, ready_at=func.now() + wait)

    async def _finish(self, job: Job, **values: Any) -> None:
        if not await self._change(job.id, job.attempts, **values):
            log.warning("Job %s finished after another worker took over", job.id)

    async def _change(self, job_id: UUID, attempt: int, **values: Any) -> bool:
        """Changes the job only while this attempt still owns it."""
        async with self._sessions.begin() as db:
            changed = await db.scalar(
                update(Job)
                .where(Job.id == job_id, Job.status == "running", Job.attempts == attempt)
                .values(**values)
                .returning(Job.id)
            )
        return changed is not None
