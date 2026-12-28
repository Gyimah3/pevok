import asyncio

import pytest

from pevok.providers.backup import AllResting, Rest, first_good


class NoKey(Exception):
    status_code = 401


class Refused(Exception):
    """Some providers refuse one answer in the same way as a key."""

    status_code = 403


class Company:
    """Answers with the model's name, or fails with what was planned for it."""

    def __init__(self, **plans: list[Exception | None]) -> None:
        self.plans = plans
        self.asked: list[str] = []

    async def __call__(self, model: str) -> str:
        self.asked.append(model)
        plan = self.plans.get(model)
        error = plan.pop(0) if plan else None
        if error:
            raise error
        return model


async def test_the_main_one_answers_alone() -> None:
    company = Company()
    assert await first_good(["main", "spare"], company, Rest()) == "main"
    assert company.asked == ["main"]


async def test_the_backup_takes_over_at_once() -> None:
    company = Company(main=[TimeoutError()])
    assert await first_good(["main", "spare"], company, Rest()) == "spare"
    assert company.asked == ["main", "spare"]


async def test_without_a_backup_the_same_one_is_tried_twice() -> None:
    company = Company(main=[TimeoutError()])
    assert await first_good(["main"], company, Rest()) == "main"
    company = Company(main=[TimeoutError(), ValueError("last")])
    with pytest.raises(ValueError, match="last"):
        await first_good(["main"], company, Rest())
    assert company.asked == ["main", "main"]


async def test_a_wrong_key_is_not_tried_again() -> None:
    company = Company(main=[NoKey(), None])
    with pytest.raises(NoKey):
        await first_good(["main"], company, Rest())
    assert company.asked == ["main"]


async def test_one_that_keeps_failing_rests_so_candidates_do_not_wait() -> None:
    now = 0.0
    rest = Rest(after=3, seconds=60, clock=lambda: now)
    company = Company(main=[TimeoutError()] * 4)
    for _ in range(3):
        await first_good(["main", "spare"], company, rest)
    company.asked.clear()
    await first_good(["main", "spare"], company, rest)
    assert company.asked == ["spare"]
    with pytest.raises(AllResting):
        await first_good(["main"], company, rest)

    now = 61.0
    company.asked.clear()
    await first_good(["main", "spare"], company, rest)  # One more failure and it rests again.
    await first_good(["main", "spare"], company, rest)
    assert company.asked == ["main", "spare", "spare"]

    now = 122.0
    await first_good(["main"], company, rest)
    company.plans["main"] = [TimeoutError()]
    company.asked.clear()
    await first_good(["main", "spare"], company, rest)
    await first_good(["main", "spare"], company, rest)
    assert company.asked == ["main", "spare", "main"]  # A success forgave the old failures.


@pytest.mark.parametrize("error", [ValueError, Refused])
async def test_one_strange_answer_does_not_stop_the_ai_for_everyone(
    error: type[Exception],
) -> None:
    rest = Rest(after=1)
    company = Company(main=[error(), error()])
    with pytest.raises(error):
        await first_good(["main"], company, rest)
    company.plans.clear()
    assert await first_good(["main"], company, rest) == "main"


async def test_stopping_the_server_is_not_a_failure() -> None:
    company = Company(main=[asyncio.CancelledError()])  # type: ignore[list-item]
    with pytest.raises(asyncio.CancelledError):
        await first_good(["main", "spare"], company, Rest())
    assert company.asked == ["main"]
