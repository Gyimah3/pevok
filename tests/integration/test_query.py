from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import Engine, event, or_
from sqlalchemy.exc import InvalidRequestError

from pevok.db.engine import Sessions
from pevok.db.query import BadQuery, Query, where
from pevok.db.tables import AnswerMessage, Base, Interview

START = datetime(2026, 1, 1, tzinfo=UTC)


@contextmanager
def queries() -> Iterator[list[str]]:
    seen: list[str] = []

    def note(_c: Any, _cur: Any, statement: str, *_: Any) -> None:
        # The server's own worker looks for jobs all the time, whatever a test does.
        if not statement.startswith("SELECT job."):
            seen.append(statement)

    event.listen(Engine, "before_cursor_execute", note)
    try:
        yield seen
    finally:
        event.remove(Engine, "before_cursor_execute", note)


@pytest_asyncio.fixture
async def ten(sessions: Sessions) -> Sessions:
    """Ten interviews, k0 to k9. Every two share a time. Each has three answers."""
    async with sessions.begin() as db:
        for n in range(10):
            row = Interview(
                email="sam@example.com",
                key_fingerprint=f"k{n}",
                plan={},
                last_seq=n,
                expires_at=START,
                created_at=START + timedelta(days=n // 2),
            )
            db.add(row)
            await db.flush()
            for m in range(3):
                db.add(
                    AnswerMessage(
                        interview_id=row.id,
                        message_id=f"m{m}",
                        turn=m,
                        question_id=f"q{m}",
                        text=f"100% of {n}",
                        seq=m,
                    )
                )
    return sessions


async def keys(sessions: Sessions, query: Query[Interview]) -> list[str]:
    async with sessions() as db:
        return [r.key_fingerprint for r in await query.order_by("last_seq").list(db, limit=100)]


Q = Query(Interview)


@pytest.mark.parametrize(
    ("lookups", "expected"),
    [
        ({"last_seq": 3}, ["k3"]),
        ({"last_seq__in": [1, 2]}, ["k1", "k2"]),
        ({"last_seq__in": []}, []),
        ({"last_seq__gt": 7}, ["k8", "k9"]),
        ({"last_seq__gte": 8}, ["k8", "k9"]),
        ({"last_seq__lt": 1}, ["k0"]),
        ({"last_seq__lte": 0}, ["k0"]),
        ({"last_seq__gte": 2, "last_seq__lt": 4}, ["k2", "k3"]),
        ({"key_fingerprint__icontains": "K5"}, ["k5"]),
        ({"key_fingerprint__startswith": "K"}, []),
        ({"answers__text__contains": "% of 4"}, ["k4"]),
        ({"answers__text__contains": "1_0"}, []),
        ({"expires_at__isnull": True}, []),
    ],
)
async def test_filters(ten: Sessions, lookups: dict[str, Any], expected: list[str]) -> None:
    assert await keys(ten, Q.filter(**lookups)) == expected


async def test_filtering_through_answers_never_repeats_a_row(ten: Sessions) -> None:
    assert len(await keys(ten, Q.filter(answers__text__startswith="100"))) == 10


async def test_filtering_from_an_answer_to_its_interview(ten: Sessions) -> None:
    async with ten() as db:
        assert await Query(AnswerMessage).filter(interview__key_fingerprint="k2").count(db) == 3


async def test_exclude_and_either_or(ten: Sessions) -> None:
    assert await keys(ten, Q.exclude(last_seq__lt=9)) == ["k9"]
    either = or_(
        where(Interview, last_seq=1),
        where(Interview, key_fingerprint="k6"),
    )
    assert await keys(ten, Q.filter(either)) == ["k1", "k6"]


async def test_first_count_and_exists(ten: Sessions) -> None:
    async with ten() as db:
        newest = await Q.order_by("-last_seq").first(db)
        assert newest is not None and newest.key_fingerprint == "k9"
        assert await Q.filter(last_seq=99).first(db) is None
        assert await Q.filter(last_seq__gte=5).count(db) == 5
        assert await Q.filter(last_seq=5).exists(db)
        assert not await Q.filter(last_seq=99).exists(db)


def test_a_query_is_never_changed_by_using_it() -> None:
    base = Query(Interview)
    base.filter(last_seq=1).order_by("last_seq")
    assert base == Query(Interview)


@pytest.mark.parametrize(
    "bad", ["nope", "last_seq__nope", "answers", "nope__text", "last_seq__gt__lt"]
)
def test_a_misspelled_field_fails_before_the_database(bad: str) -> None:
    with pytest.raises(BadQuery):
        Q.filter(**{bad: 1})


# Hidden extra queries


async def test_ten_rows_cost_the_same_as_one(ten: Sessions) -> None:
    async def cost(limit: int) -> int:
        async with ten() as db:
            with queries() as seen:
                rows = await Q.load("answers").list(db, limit=limit)
                assert sum(len(r.answers) for r in rows) == limit * 3
            return len(seen)

    assert await cost(1) == await cost(10) == 2


async def test_loading_one_parent_takes_one_query(ten: Sessions) -> None:
    async with ten() as db:
        with queries() as seen:
            rows = await Query(AnswerMessage).load("interview").list(db, limit=30)
            assert len({r.interview.key_fingerprint for r in rows}) == 10
    assert len(seen) == 1


async def test_reading_something_not_loaded_fails_at_once(ten: Sessions) -> None:
    async with ten() as db:
        row = await Q.first(db)
        assert row is not None
        with pytest.raises(InvalidRequestError, match="answers"):
            _ = row.answers


async def test_only_reads_the_named_columns(ten: Sessions) -> None:
    async with ten() as db:
        with queries() as seen:
            row = await Query(AnswerMessage).only("seq").first(db)
        assert row is not None and row.seq is not None
        assert "text" not in seen[0]
        with pytest.raises(InvalidRequestError, match="text"):
            _ = row.text


def test_no_table_may_load_related_rows_by_itself() -> None:
    lazy = [
        f"{mapper.class_.__name__}.{r.key}"
        for mapper in Base.registry.mappers
        for r in mapper.relationships
        if r.lazy != "raise"
    ]
    assert not lazy


# Pages


@pytest.mark.parametrize("order", ["created_at", "-created_at"])
async def test_pages_cover_every_row_once_even_when_times_are_equal(
    ten: Sessions, order: str
) -> None:
    seen, after = [], None
    async with ten() as db:
        while True:
            page = await Q.order_by(order).page(db, size=3, after=after)
            seen += [(r.created_at, r.id) for r in page.rows]
            after = page.next
            if after is None:
                break
    assert len(seen) == 10
    assert seen == sorted(seen, reverse=order.startswith("-"))


async def test_a_new_row_does_not_shift_the_next_page(ten: Sessions) -> None:
    newest = Q.order_by("-created_at")
    async with ten.begin() as db:
        first = await newest.page(db, size=4)
        db.add(Interview(email="sam@example.com", key_fingerprint="new", plan={}, expires_at=START))
        await db.flush()
        second = await newest.page(db, size=6, after=first.next)
    assert len({r.id for r in [*first.rows, *second.rows]}) == 10
    assert second.next is None


@pytest.mark.parametrize("bad", ["rubbish", "", "W10", "WzEsMl0"])
async def test_a_broken_page_marker_is_refused(ten: Sessions, bad: str) -> None:
    async with ten() as db:
        with pytest.raises(BadQuery):
            await Q.order_by("created_at").page(db, size=3, after=bad)


@pytest.mark.parametrize("size", [0, 101])
async def test_page_size_has_limits(ten: Sessions, size: int) -> None:
    async with ten() as db:
        with pytest.raises(BadQuery):
            await Q.order_by("created_at").page(db, size=size)
