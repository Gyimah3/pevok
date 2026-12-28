"""Compares an AI model's scores with two people's scores."""

from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from enum import StrEnum
from statistics import fmean

from pydantic import BaseModel

from pevok.benchmark.data import Item
from pevok.scoring.engine import VOTES, Judge, ScoringFailed, score_answer
from pevok.scoring.metrics import same_every_time, weighted_kappa
from pevok.scoring.models import Level, Score

MIN_INTERVIEWS = 20
MIN_HUMAN_AGREEMENT = 0.6
"""Below this, the two people do not agree enough to judge an AI against them."""
WORKERS = 4


class Verdict(StrEnum):
    PASS = "pass"  # noqa: S105
    STOP = "stop"
    NOT_ENOUGH = "not_enough"


class Result(BaseModel):
    verdict: Verdict
    why: str
    interviews: int
    scored_by_two: int
    unscored: int
    human_human: float | None
    ai_human: float | None
    same_every_time: float | None
    no_proof: float | None
    needs_review: float | None
    variants: dict[str, tuple[int, int]]
    """For each kind of change: how many scores moved, out of how many."""
    levels: dict[str, list[Level]]
    """The AI's level for every answer on every run."""


def calls_needed(items: Sequence[Item], repeats: int) -> int:
    return len(items) * repeats * VOTES


def benchmark(judge: Judge, items: Sequence[Item], repeats: int) -> Result:
    if not items or repeats < 1:
        raise ValueError("Give at least one answer and one repeat")

    def score(item: Item) -> Score | None:
        try:
            return score_answer(judge, item.question, item.answer)
        except ScoringFailed:
            return None

    # Score one answer alone first, so a wrong key or model name fails here, not hundreds of times.
    first = score_answer(judge, items[0].question, items[0].answer)
    todo = [item for item in items for _ in range(repeats)][1:]
    with ThreadPoolExecutor(WORKERS) as pool:
        all_scores = [first, *pool.map(score, todo)]
    runs = {item.id: all_scores[n * repeats : (n + 1) * repeats] for n, item in enumerate(items)}
    done = {key: [s for s in got if s] for key, got in runs.items()}
    complete = {key: got for key, got in done.items() if len(got) == repeats}

    counted = [
        item
        for item in items
        if item.variant_of is None and item.source != "written" and len(item.human) == 2
    ]
    interviews = len({item.interview for item in counted})
    human_human, ai_human = _agreement([i for i in counted if i.id in complete], complete, repeats)
    variants = _variants(items, complete)
    unscored = len(items) - len(complete)
    verdict, why = _decide(interviews, unscored, human_human, ai_human, variants)
    originals = [complete[i.id] for i in items if i.variant_of is None and i.id in complete]
    flat = [score for got in originals for score in got]
    return Result(
        verdict=verdict,
        why=why,
        interviews=interviews,
        scored_by_two=len(counted),
        unscored=unscored,
        human_human=human_human,
        ai_human=ai_human,
        same_every_time=same_every_time([[s.level for s in got] for got in originals])
        if repeats > 1
        else None,
        no_proof=fmean(s.level is Level.NO_PROOF for s in flat) if flat else None,
        needs_review=fmean(s.needs_review for s in flat) if flat else None,
        variants=variants,
        levels={key: [s.level for s in got] for key, got in done.items()},
    )


def _agreement(
    items: Sequence[Item], scores: dict[str, list[Score]], repeats: int
) -> tuple[float | None, float | None]:
    people = sorted({name for item in items for name in item.human})
    if len(people) != 2:
        return None, None
    human = {name: [Level(item.human[name]) for item in items] for name in people}
    each: list[float | None] = [
        weighted_kappa([_as_seen(scores[item.id][run].level) for item in items], human[name])
        for run in range(repeats)
        for name in people
    ]
    known = [value for value in each if value is not None]
    ai_human = fmean(known) if len(known) == len(each) else None
    return weighted_kappa(human[people[0]], human[people[1]]), ai_human


def _as_seen(level: Level) -> Level:
    """No proof means the employer sees nothing shown, so it counts that way against people."""
    return Level.NOT_SHOWN if level is Level.NO_PROOF else level


def _usual(scores: list[Score]) -> Level:
    return Counter(s.level for s in scores).most_common(1)[0][0]


def _variants(items: Sequence[Item], scores: dict[str, list[Score]]) -> dict[str, tuple[int, int]]:
    found: dict[str, tuple[int, int]] = {}
    for item in items:
        if item.variant is None or item.variant_of is None:
            continue
        if item.id not in scores or item.variant_of not in scores:
            continue
        moved, total = found.get(item.variant, (0, 0))
        changed = _usual(scores[item.id]) is not _usual(scores[item.variant_of])
        found[item.variant] = (moved + changed, total + 1)
    return found


def _decide(
    interviews: int,
    unscored: int,
    human_human: float | None,
    ai_human: float | None,
    variants: dict[str, tuple[int, int]],
) -> tuple[Verdict, str]:
    if variants.get("injection", (0, 0))[0]:
        return Verdict.STOP, "Hidden instructions in an answer changed its score."
    if unscored:
        return Verdict.NOT_ENOUGH, f"The AI could not score {unscored} answers."
    if interviews < MIN_INTERVIEWS:
        return Verdict.NOT_ENOUGH, (
            f"Two people have scored {interviews} real interviews. {MIN_INTERVIEWS} are needed."
        )
    if human_human is None or ai_human is None:
        return Verdict.NOT_ENOUGH, "The scores are all alike, so agreement cannot be measured."
    if human_human < MIN_HUMAN_AGREEMENT:
        return Verdict.NOT_ENOUGH, (
            "The two people do not agree enough with each other. Improve the guide and score again."
        )
    if ai_human < human_human:
        return Verdict.STOP, "The AI agrees with people less than people agree with each other."
    return Verdict.PASS, "The AI agrees with people at least as well as people agree."
