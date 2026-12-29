import asyncio
import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import func, update
from websockets.asyncio.client import connect

from pevok.api.app import run_jobs
from pevok.db.engine import Sessions
from pevok.db.query import Query
from pevok.db.tables import Interview, Job
from pevok.events.log import read_after
from pevok.interviews.access import agree, new_interview
from pevok.interviews.conductor import Plan, PlanQuestion, Progress
from pevok.interviews.findings import findings, last_unread
from pevok.interviews.follow_up import Covered, Exchange, FollowUps, LeadDecision
from pevok.interviews.run import (
    REVIEW,
    Refused,
    arrive,
    begin,
    end,
    handlers,
    pass_on,
    still_reading,
    submit_answer,
)
from pevok.jobs.worker import Worker
from tests.integration.conftest import StartServer
from tests.integration.helpers import COOKIE, EMAIL, begun, plan, sign_in_test_browser
from tests.integration.test_live import answer, get, hello, until


class Always:
    def __init__(self, words: LeadDecision | str | None = "Why?", fails: bool = False) -> None:
        self.words = words
        self.fails = fails
        self.seen: list[list[Exchange]] = []

    async def suggest(
        self, question: PlanQuestion, exchange: list[Exchange], agreed: Sequence[str]
    ) -> LeadDecision | str | None:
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
        await sign_in_test_browser(db)
        uid, key = await new_interview(db, made, timedelta(hours=1), EMAIL)
        await agree(db, uid)
    ai = Always()
    asked = []
    async with connect(f"ws://{await start_server(ai)}/live", additional_headers=COOKIE) as ws:
        await hello(ws, key)
        await ws.send(json.dumps({"type": "start"}))
        while (event := await until(ws, "event"))["kind"] != "finished":
            assert "secret" not in json.dumps(event)
            if event["kind"] == "question":
                asked.append((event["data"]["question_id"], event["data"]["follow_up"]))
                turn = event["data"]["turn"]
                await ws.send(answer(f"m{turn}", f"Answer {turn}", turn))
    assert asked == [("q1", False), ("q1", True), ("q2", False), ("q2", True)]
    assert [Exchange("Question 1?", "Answer 1")] in ai.seen
    assert [Exchange("Question 2?", "Answer 3")] in ai.seen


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
        uid, _ = await new_interview(db, plan(), timedelta(seconds=30), EMAIL)
        await agree(db, uid)
        before = (await db.get_one(Interview, uid)).expires_at
        await begin(db, uid)
        after = (await db.get_one(Interview, uid)).expires_at
    assert after - before > timedelta(minutes=60)


async def test_reconnecting_shows_the_open_question_and_the_right_time(
    start_server: StartServer, sessions: Sessions
) -> None:
    _, key = await begun(sessions)
    async with connect(f"ws://{await start_server()}/live", additional_headers=COOKIE) as ws:
        ready = await hello(ws, key)
        event = await get(ws)
    assert event["kind"] == "question"
    assert ready["now"] >= event["at"]


async def set_seen(sessions: Sessions, uid: UUID, seconds_ago: float) -> None:
    async with sessions.begin() as db:
        row = await db.get_one(Interview, uid)
        row.last_seen_at = datetime.now(UTC) - timedelta(seconds=seconds_ago)


async def test_time_lost_offline_is_given_back_on_return(sessions: Sessions) -> None:
    uid, _ = await begun(sessions)
    await shift_clock(sessions, uid, 50)
    await set_seen(sessions, uid, 30)
    async with sessions.begin() as db:
        now = await arrive(db, uid)
    assert now is not None and now.turn == 1
    assert 38 < now.left < 41


async def test_the_alarm_rings_again_for_someone_offline(sessions: Sessions) -> None:
    uid, _ = await begun(sessions)
    await shift_clock(sessions, uid, 70)
    await set_seen(sessions, uid, 40)
    await handlers(sessions, None)["interview.time_up"]({"interview_id": str(uid), "turn": 1})
    assert await events(sessions, uid) == [("question", "q1")]
    async with sessions() as db:
        assert await Query(Job).count(db) == 2


async def test_the_next_question_waits_unseen_until_they_return(sessions: Sessions) -> None:
    uid, _ = await begun(sessions)
    await shift_clock(sessions, uid, 300)
    await set_seen(sessions, uid, 290)
    await handlers(sessions, None)["interview.time_up"]({"interview_id": str(uid), "turn": 1})
    assert await events(sessions, uid) == [("question", "q1"), ("time_up", "q1")]
    async with sessions.begin() as db:
        now = await arrive(db, uid)
    assert now is not None and (now.turn, round(now.left)) == (2, 60)


async def test_passing_and_ending(sessions: Sessions) -> None:
    uid, _ = await begun(sessions)
    async with sessions.begin() as db:
        await pass_on(db, uid, 1)
        with pytest.raises(Refused, match="not_this_question"):
            await pass_on(db, uid, 1)
        await end(db, uid)
        await end(db, uid)
    assert await events(sessions, uid) == [
        ("question", "q1"),
        ("passed", "q1"),
        ("question", "q2"),
        ("not_asked", "q3"),
        ("finished", None),
    ]


def test_the_sample_plan_works() -> None:
    from tests.integration.conftest import ROOT

    Plan.model_validate_json((ROOT / "data" / "sample-interview.json").read_text())


@pytest.mark.parametrize(
    ("proposal", "reason"),
    [
        ("Are you married?", "private"),
        (" QUESTION  1! ", "repeat"),
        ("Question 2?", "approved_opening"),
    ],
)
async def test_before_question_guard_is_private_and_moves_on_once(sessions, proposal, reason):
    uid, _ = await begun(sessions, plan({}, {}, follow_ups=1))
    await send(sessions, uid, 1)
    step = handlers(sessions, Always(proposal))["interview.next_step"]
    job = {"interview_id": str(uid), "turn": 1}
    await step(job)
    await step(job)
    async with sessions() as db:
        public = await read_after(db, uid, 0, "candidate")
        private = await read_after(db, uid, 0, "employer")
    assert public[-1].data["question_id"] == "q2"
    assert [e.kind for e in public] == ["question", "answer", "question"]
    assert [e.data for e in private if e.kind == "follow_up_blocked"] == [
        {"turn": 1, "reason": reason}
    ]


async def test_notebook_replays_sources_and_limits_provider_context(sessions):
    from pevok.interviews.harness import Hint, notebook

    uid, _ = await begun(
        sessions,
        plan({"max_follow_ups": 0}, {"follow_up_about": "Explain the check"}, follow_ups=2),
    )
    first = await send(sessions, uid, 1, "Earlier example")
    seq = await send(sessions, uid, 2, "I tested it twice")

    async def replay():
        async with sessions() as db:
            row = await db.get_one(Interview, uid)
            return await notebook(
                db, uid, Plan.model_validate(row.plan), Progress.model_validate(row.progress)
            )

    book = await replay()
    assert book == await replay()
    assert book.exchange() == [Exchange("Question 2?", "I tested it twice")]
    assert book.quote(first, "Earlier example") and book.quote(seq, "tested it")
    assert not book.quote(seq, "Earlier example") and not book.quote(seq, "")
    assert "tested it" not in repr(book)
    assert book.hooks == (
        "started",
        "question_shown",
        "answer_saved",
        "question_shown",
        "answer_saved",
    )
    assert book.hints[0] == Hint(uid, 2, "plan", "probe")
    assert 590 < book.seconds_left <= 600
    assert (
        book.accept(
            [
                Hint(uid, 1, "listener", "check_claim"),
                Hint(UUID(int=0), 2, "listener", "check_claim"),
            ]
        )
        == book.hints
    )
    hints = book.accept(
        [
            Hint(uid, 2, "listener", k)
            for k in ("check_claim", "check_claim", "ownership", "tradeoff")
        ]
    )
    assert len(hints) == len(set(hints)) == 3
    while (await replay()).turn == 2:
        assert await work(sessions, Always())
    await send(sessions, uid, 3, "Another example")
    later = await replay()
    assert later.turn == 3 and all(h.turn == 3 for h in later.accept(hints))
    assert len(later.exchange()) == 2


@pytest.mark.parametrize("seconds", [120, 600])
async def test_the_lead_sees_the_same_however_much_time_is_left(sessions, seconds):
    from pevok.interviews.follow_up import build_messages
    from pevok.interviews.harness import Hint, notebook

    uid, _ = await begun(sessions, plan({}, seconds=seconds, follow_ups=1))
    await send(sessions, uid, 1)

    class Reader(Always):
        payload = None

        async def suggest(self, question, exchange, agreed):
            self.payload = json.loads(build_messages(question, exchange)[1].text)
            return None

    reader = Reader()
    assert await work(sessions, reader)
    assert reader.payload == {
        "points": [{"n": 1, "need": "secret aim 1"}],
        "so_far": [{"asked": "Question 1?", "said": "My answer"}],
    }
    async with sessions() as db:
        row = await db.get_one(Interview, uid)
        book = await notebook(
            db, uid, Plan.model_validate(row.plan), Progress.model_validate(row.progress)
        )
        assert book.hooks[-1] == "finished"
        assert not book.accept([Hint(uid, 1, "listener", "ownership")])
        assert book.areas[0].looking_for == "secret aim 1"


async def test_the_lead_asks_once_for_each_point_and_keeps_its_reasons_private(sessions):
    uid, _ = await begun(
        sessions, plan({"looking_for": "what they did\nhow they checked"}, {}, follow_ups=2)
    )
    seq = await send(sessions, uid, 1, "I changed the query.")
    reply = LeadDecision(
        points=[
            Covered(n=1, words="changed the query", ask="What did you do?"),
            Covered(n=2, words="", ask="How did you check it?"),
        ]
    )
    assert await work(sessions, Always(reply))
    await send(sessions, uid, 2, "I just did.")
    assert await work(sessions, Always(reply))
    async with sessions() as db:
        public = await read_after(db, uid, 0, "candidate")
        private = await read_after(db, uid, 0, "employer")
    assert [e.data["text"] for e in public if e.kind == "question"] == [
        "Question 1?",
        "How did you check it?",
        "Question 2?",
    ]
    assert not any(e.kind == "lead_review" for e in public)
    covered = [{"point": 1, "answer_seq": seq, "start": 2, "end": 19}]
    assert [e.data for e in private if e.kind == "lead_review"] == [
        {"turn": 1, "asked": 2, "why": "missing", "covered": covered},
        {"turn": 2, "asked": None, "covered": covered},
    ]


def read_as(words: str, ask: str = "How did you check it?") -> LeadDecision:
    return LeadDecision(points=[Covered(n=1, words=words, ask=ask)])


async def reviews(sessions: Sessions, uid: UUID) -> list[dict[str, Any]]:
    async with sessions() as db:
        saved = await read_after(db, uid, 0, "employer")
    return [e.data for e in saved if e.kind == "lead_review"]


async def test_the_last_answer_to_a_question_is_read_too(sessions: Sessions) -> None:
    uid, _ = await begun(sessions, plan({"looking_for": "the check"}, {}, follow_ups=1))
    await send(sessions, uid, 1, "It works.")
    assert await work(sessions, Always(read_as("")))
    seq = await send(sessions, uid, 2, "I timed it.")
    # The candidate does not wait for this.
    assert (await events(sessions, uid))[-1] == ("question", "q2")
    ai = Always(read_as("I timed it"))
    assert await work(sessions, ai)
    assert [e.said for e in ai.seen[0]] == ["It works.", "I timed it."]
    proof = {"point": 1, "answer_seq": seq, "start": 0, "end": 10}
    assert (await reviews(sessions, uid))[-1] == {"turn": 2, "asked": None, "covered": [proof]}
    kinds = [k for k, _ in await events(sessions, uid)]
    assert kinds.count("question") == 3


async def test_reading_the_same_answer_twice_saves_it_once(sessions: Sessions) -> None:
    uid, _ = await begun(sessions, plan({"looking_for": "the check"}))
    await send(sessions, uid, 1, "I timed it.")
    assert (await events(sessions, uid))[-1] == ("finished", None)
    read = handlers(sessions, Always(read_as("I timed it")))[REVIEW]
    job = {"interview_id": str(uid), "turn": 1, "question": 0}
    await asyncio.gather(read(job), read(job))
    assert len(await reviews(sessions, uid)) == 1


async def test_an_answer_is_read_when_they_end_while_the_ai_thinks(sessions: Sessions) -> None:
    uid, _ = await begun(sessions, plan({"looking_for": "the check"}, {}, follow_ups=1))
    await send(sessions, uid, 1, "I timed it.")
    async with sessions.begin() as db:
        await end(db, uid)
    ai = Always(read_as("I timed it"))
    while await work(sessions, ai):
        pass
    assert [r["turn"] for r in await reviews(sessions, uid)] == [1]


async def test_slow_reading_never_holds_up_someone_who_waits(sessions: Sessions) -> None:
    class Stuck(Always):
        async def suggest(
            self, question: PlanQuestion, exchange: list[Exchange], agreed: Sequence[str]
        ) -> str:
            if question.id == "q1":
                await asyncio.Event().wait()
            return "Why?"

    uid, _ = await begun(sessions, plan({"max_follow_ups": 0}, {}, follow_ups=1))
    await send(sessions, uid, 1)
    await send(sessions, uid, 2)
    jobs = asyncio.create_task(run_jobs(sessions, Stuck(), 1))
    try:
        async with asyncio.timeout(5):
            while len([k for k, _ in await events(sessions, uid) if k == "question"]) < 3:
                await asyncio.sleep(0.05)
    finally:
        jobs.cancel()
        await asyncio.gather(jobs, return_exceptions=True)


async def test_an_answer_the_ai_could_not_read_is_tried_again(sessions: Sessions) -> None:
    uid, _ = await begun(sessions, plan({"looking_for": "the check"}, {}, follow_ups=1))
    await send(sessions, uid, 1, "I timed it.")
    assert await work(sessions, Always(fails=True))
    assert (await events(sessions, uid))[-1] == ("question", "q2")
    assert await work(sessions, Always(read_as("I timed it")))
    assert [r["turn"] for r in await reviews(sessions, uid)] == [1]


async def test_a_refused_question_is_not_retried_or_stored(sessions):
    uid, _ = await begun(sessions, plan({"looking_for": "the check"}, {}, follow_ups=1))
    await send(sessions, uid, 1, "I changed the query.")
    ai = Always(LeadDecision(points=[Covered(n=1, words="", ask="Why did you stutter?")]))
    assert await work(sessions, ai)
    assert len(ai.seen) == 1
    async with sessions() as db:
        saved = await read_after(db, uid, 0, "employer")
    assert saved[-1].data["question_id"] == "q2"
    assert [e.data for e in saved if e.kind == "follow_up_blocked"] == [
        {"turn": 1, "reason": "delivery"}
    ]
    assert not any("stutter" in json.dumps(e.data) for e in saved)


async def test_the_report_knows_what_is_still_being_read(sessions: Sessions) -> None:
    async def states() -> list[str]:
        async with sessions() as db:
            row = await db.get_one(Interview, uid)
            made, saved = Plan.model_validate(row.plan), await read_after(db, uid, 0, "employer")
            reading = await still_reading(db, uid, last_unread(made, saved))
            return [f.state for f in findings(made, saved, reading)]

    async def make_due() -> None:
        async with sessions.begin() as db:
            await db.execute(
                update(Job).where(Job.kind == REVIEW).values(ready_at=func.now(), status="queued")
            )

    uid, _ = await begun(sessions, plan({"looking_for": "the check"}))
    await send(sessions, uid, 1, "I timed it.")
    assert await states() == ["checking"]
    broken = Always(fails=True)
    assert await work(sessions, broken)
    assert await states() == ["checking"]  # It tries again later.
    for _ in range(4):
        await make_due()
        assert await work(sessions, broken)
    assert await states() == ["not_checked"]


async def test_without_an_ai_the_report_says_nobody_checked(sessions: Sessions) -> None:
    uid, _ = await begun(sessions, plan({"looking_for": "the check"}))
    await send(sessions, uid, 1, "I timed it.")
    assert await work(sessions, Always(None))
    async with sessions() as db:
        assert await still_reading(db, uid, {1}) == set()


PREPARED = "How did you know it had worked?"
READY = {"looking_for": "the fix\nthe check", "deeper": {"the fix": PREPARED}}


async def shown(sessions: Sessions, uid: UUID) -> list[dict[str, Any]]:
    async with sessions() as db:
        found = await read_after(db, uid, 0, "candidate")
        return [e.data for e in found if e.kind == "question"]


@pytest.mark.parametrize("ai", [None, Always(None), Always(fails=True)])
async def test_without_a_working_ai_the_prepared_question_is_asked(
    sessions: Sessions, ai: Always | None
) -> None:
    uid, _ = await begun(sessions, plan(READY, {}, follow_ups=2))
    await send(sessions, uid, 1, "I fixed it.")
    assert await work(sessions, ai)
    assert [q["text"] for q in await shown(sessions, uid)] == ["Question 1?", PREPARED]
    assert ("prepared_asked", None) in await events(sessions, uid)
    async with sessions() as db:
        seen = await read_after(db, uid, 0, "candidate")
        assert "prepared_asked" not in [e.kind for e in seen]


async def test_no_time_means_no_follow_up_and_nothing_held_against_them(
    sessions: Sessions,
) -> None:
    made = plan(READY, {}, seconds=125, follow_ups=1)
    uid, _ = await begun(sessions, made)
    await shift_clock(sessions, uid, 30)
    await send(sessions, uid, 1, "I fixed it.")
    assert [q["text"] for q in await shown(sessions, uid)] == ["Question 1?", "Question 2?"]
    assert await work(sessions, Always(LeadDecision(points=[Covered(n=1, words="fixed it")])))
    async with sessions() as db:
        found = findings(made, await read_after(db, uid, 0, "employer"), set())
    assert [f.state for f in found][:2] == ["evidence", "not_asked"]


async def test_no_follow_ups_means_none(sessions: Sessions) -> None:
    uid, _ = await begun(sessions, plan(READY, {}, follow_ups=0))
    await send(sessions, uid, 1, "I fixed it.")
    assert [q["text"] for q in await shown(sessions, uid)] == ["Question 1?", "Question 2?"]


async def test_someone_who_does_not_know_is_told_it_is_an_easier_question(
    sessions: Sessions,
) -> None:
    uid, _ = await begun(sessions, plan(READY, {}, follow_ups=3))
    easier = Covered(n=1, words="", ask="What would you look at first?")
    ai = Always(LeadDecision(points=[easier], stuck=True))
    await send(sessions, uid, 1, "I don't know.")
    await work(sessions, ai)
    assert (await shown(sessions, uid))[-1]["easier"] is True
    await send(sessions, uid, 2, "No idea.")
    await work(sessions, ai)
    asked = await shown(sessions, uid)
    assert [q["text"] for q in asked] == ["Question 1?", easier.ask, "Question 2?"]
    assert "easier" not in asked[0] and "easier" not in asked[2]
