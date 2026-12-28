import asyncio
import json
from datetime import timedelta
from uuid import UUID

import pytest
from websockets.asyncio.client import connect

from pevok.db.engine import Sessions
from pevok.db.tables import Interview
from pevok.events.log import read_after
from pevok.interviews.access import new_interview
from pevok.interviews.conductor import Plan, PlanQuestion, Progress
from pevok.interviews.follow_up import Exchange, FollowUps
from pevok.interviews.run import Refused, begin, handlers, submit_answer
from pevok.jobs.worker import Worker
from tests.integration.conftest import StartServer
from tests.integration.helpers import begun, plan
from tests.integration.test_live import answer, get, hello, until


class Always:
    def __init__(self, words: str | None = "Why?", fails: bool = False) -> None:
        self.words = words
        self.fails = fails
        self.seen: list[list[Exchange]] = []

    async def suggest(self, question: PlanQuestion, exchange: list[Exchange]) -> str | None:
        self.seen.append(exchange)
        if self.fails:
            raise ConnectionError("private words")
        return self.words


async def send(sessions: Sessions, uid: UUID, turn: int, text: str = "My answer") -> int:
    async with sessions.begin() as db:
        return await submit_answer(db, uid, f"m{turn}", turn, text)


async def events(sessions: Sessions, uid: UUID) -> list[tuple[str, str | None]]:
    async with sessions() as db:
        return [
            (e.kind, e.data.get("question_id")) for e in await read_after(db, uid, 0, "employer")
        ]


async def work(sessions: Sessions, follow_ups: FollowUps | None) -> bool:
    return await Worker(sessions, handlers(sessions, follow_ups)).run_one()


async def shift_clock(sessions: Sessions, uid: UUID, seconds: float) -> None:
    """Makes it look as if the open question was asked earlier."""
    async with sessions.begin() as db:
        row = await db.get_one(Interview, uid)
        p = Progress.model_validate(row.progress)
        assert p.asked_at is not None
        moved = p.model_copy(update={"asked_at": p.asked_at - timedelta(seconds=seconds)})
        row.progress = moved.model_dump(mode="json")


async def test_a_whole_interview_over_the_live_connection(
    start_server: StartServer, sessions: Sessions
) -> None:
    made = plan({}, {}, follow_ups=1)
    async with sessions.begin() as db:
        _, key = await new_interview(db, made, timedelta(hours=1))
    ai = Always()
    asked = []
    async with connect(f"ws://{await start_server(ai)}/live") as ws:
        await hello(ws, key)
        await ws.send(json.dumps({"type": "start"}))
        while (event := await until(ws, "event"))["kind"] != "finished":
            assert "secret" not in json.dumps(event)
            if event["kind"] == "question":
                asked.append((event["data"]["question_id"], event["data"]["follow_up"]))
                turn = event["data"]["turn"]
                await ws.send(answer(f"m{turn}", f"Answer {turn}", turn))
    assert asked == [("q1", False), ("q1", True), ("q2", False), ("q2", True)]
    assert ai.seen == [
        [Exchange("Question 1?", "Answer 1")],
        [Exchange("Question 2?", "Answer 3")],
    ]


async def test_starting_many_times_asks_one_question(sessions: Sessions) -> None:
    uid, _ = await begun(sessions)

    async def again() -> None:
        async with sessions.begin() as db:
            await begin(db, uid)

    await asyncio.gather(*(again() for _ in range(4)))
    assert await events(sessions, uid) == [("question", "q1")]


async def test_sending_the_same_answer_many_times_saves_it_once(sessions: Sessions) -> None:
    uid, _ = await begun(sessions)
    assert await asyncio.gather(*(send(sessions, uid, 1) for _ in range(5))) == [2] * 5
    assert await events(sessions, uid) == [("question", "q1"), ("answer", "q1"), ("question", "q2")]


@pytest.mark.parametrize("turn", [2, 99])
async def test_only_the_open_question_can_be_answered(sessions: Sessions, turn: int) -> None:
    uid, _ = await begun(sessions)
    with pytest.raises(Refused, match="not_this_question"):
        await send(sessions, uid, turn)


async def test_a_second_answer_to_the_same_question_is_refused(sessions: Sessions) -> None:
    uid, _ = await begun(sessions)
    await send(sessions, uid, 1)
    async with sessions.begin() as db:
        with pytest.raises(Refused, match="not_this_question"):
            await submit_answer(db, uid, "other", 1, "Better answer")


async def test_a_late_answer_is_refused_and_the_interview_goes_on(sessions: Sessions) -> None:
    uid, _ = await begun(sessions)
    await shift_clock(sessions, uid, 70)
    with pytest.raises(Refused, match="time_up"):
        await send(sessions, uid, 1)


async def test_the_alarm_moves_a_silent_candidate_on_once(sessions: Sessions) -> None:
    uid, _ = await begun(sessions)
    await shift_clock(sessions, uid, 70)
    ring = handlers(sessions, None)["interview.time_up"]
    job = {"interview_id": str(uid), "turn": 1}
    await asyncio.gather(ring(job), ring(job))
    assert await events(sessions, uid) == [
        ("question", "q1"),
        ("time_up", "q1"),
        ("question", "q2"),
    ]


async def test_the_alarm_is_not_ready_before_its_time(sessions: Sessions) -> None:
    await begun(sessions)
    assert not await work(sessions, None)


async def test_a_broken_ai_never_stops_the_interview(sessions: Sessions) -> None:
    uid, _ = await begun(sessions, plan({}, {}, follow_ups=1))
    await send(sessions, uid, 1)
    assert await work(sessions, Always(fails=True))
    assert await events(sessions, uid) == [
        ("question", "q1"),
        ("answer", "q1"),
        ("follow_up_failed", None),
        ("question", "q2"),
    ]


async def test_the_same_step_run_twice_asks_once(sessions: Sessions) -> None:
    uid, _ = await begun(sessions, plan({}, {}, follow_ups=1))
    await send(sessions, uid, 1)
    step = handlers(sessions, Always())["interview.next_step"]
    job = {"interview_id": str(uid), "turn": 1}
    await asyncio.gather(step(job), step(job))
    assert [k for k, _ in await events(sessions, uid)] == ["question", "answer", "question"]


async def test_a_finished_interview_takes_no_more_answers(sessions: Sessions) -> None:
    uid, _ = await begun(sessions, plan({}))
    await send(sessions, uid, 1)
    assert (await events(sessions, uid))[-1] == ("finished", None)
    with pytest.raises(Refused, match="interview_closed"):
        await send(sessions, uid, 2)


async def test_skipped_questions_are_told_to_the_employer_only(sessions: Sessions) -> None:
    uid, _ = await begun(sessions, plan({}, {"required": False}, {}, seconds=130))
    await shift_clock(sessions, uid, 30)
    await send(sessions, uid, 1)
    assert ("skipped", "q2") in await events(sessions, uid)
    async with sessions() as db:
        assert "skipped" not in [e.kind for e in await read_after(db, uid, 0, "candidate")]


async def test_starting_in_time_keeps_the_link_open_to_the_end(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        uid, _ = await new_interview(db, plan(), timedelta(seconds=30))
        before = (await db.get_one(Interview, uid)).expires_at
        await begin(db, uid)
        after = (await db.get_one(Interview, uid)).expires_at
    assert after - before > timedelta(minutes=60)


async def test_reconnecting_shows_the_open_question_and_the_right_time(
    start_server: StartServer, sessions: Sessions
) -> None:
    _, key = await begun(sessions)
    async with connect(f"ws://{await start_server()}/live") as ws:
        ready = await hello(ws, key)
        event = await get(ws)
    assert event["kind"] == "question"
    assert ready["now"] >= event["at"]


def test_the_sample_plan_works() -> None:
    from tests.integration.conftest import ROOT

    Plan.model_validate_json((ROOT / "data" / "sample-interview.json").read_text())
