import asyncio
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select

from pevok.db.engine import Sessions
from pevok.db.tables import Job
from pevok.jobs.queue import enqueue
from pevok.jobs.worker import Worker

FAST = timedelta(milliseconds=300)


async def add(sessions: Sessions, unique: str = "a") -> None:
    async with sessions.begin() as db:
        await enqueue(db, "work", {"n": 1}, unique)


async def only_job(sessions: Sessions) -> Job:
    async with sessions() as db:
        return (await db.scalars(select(Job))).one()


def worker(sessions: Sessions, handler: Any, **options: Any) -> Worker:
    return Worker(sessions, {"work": handler}, lease=FAST, retry_after=timedelta(0), **options)


async def test_a_job_is_done_once_by_two_workers(sessions: Sessions) -> None:
    done: list[dict[str, Any]] = []

    async def handler(data: dict[str, Any]) -> None:
        await asyncio.sleep(0.05)
        done.append(data)

    await add(sessions)
    ran = await asyncio.gather(*(worker(sessions, handler).run_one() for _ in range(2)))
    assert sorted(ran) == [False, True]
    assert done == [{"n": 1}]
    assert (await only_job(sessions)).status == "done"


async def test_the_same_job_is_queued_once(sessions: Sessions) -> None:
    await add(sessions)
    await add(sessions)
    assert (await only_job(sessions)).status == "queued"


async def test_a_job_disappears_if_the_answer_was_not_saved(sessions: Sessions) -> None:
    with pytest.raises(RuntimeError):
        async with sessions.begin() as db:
            await enqueue(db, "work", {}, "a")
            raise RuntimeError

    async def handler(data: dict[str, Any]) -> None: ...

    assert not await worker(sessions, handler).run_one()


async def test_a_long_job_keeps_its_place(sessions: Sessions) -> None:
    async def slow(data: dict[str, Any]) -> None:
        await asyncio.sleep(0.8)

    await add(sessions)
    first = asyncio.create_task(worker(sessions, slow).run_one())
    await asyncio.sleep(0.5)
    assert not await worker(sessions, slow).run_one()
    assert await first
    assert (await only_job(sessions)).attempts == 1


async def test_another_worker_takes_over_after_a_crash(sessions: Sessions) -> None:
    async def hangs(data: dict[str, Any]) -> None:
        await asyncio.sleep(60)

    async def works(data: dict[str, Any]) -> None: ...

    await add(sessions)
    crashed = asyncio.create_task(worker(sessions, hangs).run_one())
    await asyncio.sleep(0.1)
    crashed.cancel()
    await asyncio.gather(crashed, return_exceptions=True)
    await asyncio.sleep(0.4)
    assert await worker(sessions, works).run_one()
    job = await only_job(sessions)
    assert (job.status, job.attempts) == ("done", 2)


async def test_a_failing_job_is_tried_again_then_set_aside(sessions: Sessions) -> None:
    async def fails(data: dict[str, Any]) -> None:
        raise ValueError("private words from an answer")

    await add(sessions)
    failing = worker(sessions, fails, max_attempts=2)
    assert await failing.run_one()
    assert (await only_job(sessions)).status == "queued"
    assert await failing.run_one()
    job = await only_job(sessions)
    assert (job.status, job.last_error) == ("dead", "ValueError")
    assert not await failing.run_one()


async def test_a_job_that_keeps_crashing_workers_is_set_aside(sessions: Sessions) -> None:
    async def hangs(data: dict[str, Any]) -> None:
        await asyncio.sleep(60)

    await add(sessions)
    crashed = asyncio.create_task(worker(sessions, hangs, max_attempts=1).run_one())
    await asyncio.sleep(0.1)
    crashed.cancel()
    await asyncio.gather(crashed, return_exceptions=True)
    await asyncio.sleep(0.4)
    assert not await worker(sessions, hangs, max_attempts=1).run_one()
    assert (await only_job(sessions)).status == "dead"
