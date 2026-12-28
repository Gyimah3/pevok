"""How much two sets of scores agree."""

from collections import Counter
from collections.abc import Sequence

from pevok.scoring.models import Level

_PLACE = {Level.NOT_SHOWN: 0, Level.PARTLY: 1, Level.SHOWN: 2}
_FAR = 2


def _distance(a: Level, b: Level) -> float:
    return float(((_PLACE[a] - _PLACE[b]) / _FAR) ** 2)


def weighted_kappa(a: Sequence[Level], b: Sequence[Level]) -> float | None:
    """Cohen's kappa with squared weights: 1 is full agreement, 0 is no better than luck.

    None means the scores never vary, so luck and real agreement look the same.
    """
    if len(a) != len(b):
        raise ValueError(f"Lists differ in length: {len(a)} and {len(b)}")
    if not a:
        return None
    n = len(a)
    observed = sum(_distance(x, y) for x, y in zip(a, b, strict=True)) / n
    count_a, count_b = Counter(a), Counter(b)
    by_luck = sum(count_a[x] * count_b[y] * _distance(x, y) for x in count_a for y in count_b) / (
        n * n
    )
    return None if by_luck == 0 else 1 - observed / by_luck


def same_every_time(runs: Sequence[Sequence[Level]]) -> float | None:
    """Share of answers that got one and the same level on every run."""
    if not runs:
        return None
    return sum(len(set(levels)) == 1 for levels in runs) / len(runs)
