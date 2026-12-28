import asyncio
from datetime import timedelta

from pevok.db.engine import Sessions
from pevok.events.log import append, read_after
from pevok.interviews.access import find_open_interview, new_interview
from tests.integration.helpers import EMAIL, plan


async def test_the_key_opens_only_its_own_interview(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        first, first_key = await new_interview(db, plan(), timedelta(hours=1), EMAIL)
        await new_interview(db, plan(), timedelta(hours=1), EMAIL)
    async with sessions() as db:
        assert await find_open_interview(db, first_key) == first
        assert await find_open_interview(db, "wrong") is None


async def test_an_expired_key_opens_nothing(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        _, key = await new_interview(db, plan(), timedelta(seconds=-1), EMAIL)
    async with sessions() as db:
        assert await find_open_interview(db, key) is None


async def test_events_are_numbered_without_gaps_or_repeats(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        interview, _ = await new_interview(db, plan(), timedelta(hours=1), EMAIL)

    async def add(n: int) -> None:
        async with sessions.begin() as db:
            await append(db, interview, "note", {"n": n}, "candidate")

    await asyncio.gather(*(add(n) for n in range(12)))
    async with sessions() as db:
        events = await read_after(db, interview, 0, "candidate")
    assert [e.seq for e in events] == list(range(1, 13))


async def test_the_candidate_never_receives_employer_events(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        interview, _ = await new_interview(db, plan(), timedelta(hours=1), EMAIL)
        await append(db, interview, "score", {"level": "shown"}, "employer")
        await append(db, interview, "note", {"text": "Hi"}, "candidate")
    async with sessions() as db:
        assert [e.kind for e in await read_after(db, interview, 0, "candidate")] == ["note"]
        assert len(await read_after(db, interview, 0, "employer")) == 2
