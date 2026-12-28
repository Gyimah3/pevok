import asyncio
from datetime import timedelta

import pytest

from pevok.db.engine import Sessions
from pevok.events.log import append, read_after
from pevok.interviews.access import find_open_interview, new_interview
from pevok.interviews.answers import AnswerRefused, submit_answer


async def test_the_key_opens_only_its_own_interview(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        first, first_key = await new_interview(db, timedelta(hours=1))
        await new_interview(db, timedelta(hours=1))
    async with sessions() as db:
        assert await find_open_interview(db, first_key) == first
        assert await find_open_interview(db, "wrong") is None


async def test_an_expired_key_opens_nothing(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        _, key = await new_interview(db, timedelta(seconds=-1))
    async with sessions() as db:
        assert await find_open_interview(db, key) is None


async def test_sending_the_same_answer_twice_saves_it_once(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        interview, _ = await new_interview(db, timedelta(hours=1))

    async def send() -> int:
        async with sessions.begin() as db:
            return await submit_answer(db, interview, "m1", "q1", "My answer")

    assert await asyncio.gather(*(send() for _ in range(5))) == [1] * 5
    async with sessions() as db:
        assert len(await read_after(db, interview, 0, "candidate")) == 1


async def test_a_reused_message_id_with_other_words_is_refused(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        interview, _ = await new_interview(db, timedelta(hours=1))
        await submit_answer(db, interview, "m1", "q1", "First")
        with pytest.raises(AnswerRefused, match="message_id_reused"):
            await submit_answer(db, interview, "m1", "q1", "Second")


async def test_an_expired_interview_takes_no_more_answers(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        interview, _ = await new_interview(db, timedelta(seconds=-1))
        with pytest.raises(AnswerRefused, match="interview_closed"):
            await submit_answer(db, interview, "m1", "q1", "Late")


async def test_events_are_numbered_without_gaps_or_repeats(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        interview, _ = await new_interview(db, timedelta(hours=1))

    async def add(n: int) -> None:
        async with sessions.begin() as db:
            await append(db, interview, "note", {"n": n}, "candidate")

    await asyncio.gather(*(add(n) for n in range(12)))
    async with sessions() as db:
        events = await read_after(db, interview, 0, "candidate")
    assert [e.seq for e in events] == list(range(1, 13))


async def test_the_candidate_never_receives_employer_events(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        interview, _ = await new_interview(db, timedelta(hours=1))
        await append(db, interview, "score", {"level": "shown"}, "employer")
        await append(db, interview, "question", {"text": "Hi"}, "candidate")
    async with sessions() as db:
        assert [e.kind for e in await read_after(db, interview, 0, "candidate")] == ["question"]
        assert len(await read_after(db, interview, 0, "employer")) == 2
