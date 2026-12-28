import pytest

from pevok.scoring.metrics import same_every_time, weighted_kappa
from pevok.scoring.models import Level

S, P, N = Level.SHOWN, Level.PARTLY, Level.NOT_SHOWN


def test_perfect_and_opposite_agreement() -> None:
    assert weighted_kappa([S, P, N], [S, P, N]) == 1
    assert weighted_kappa([S, N], [N, S]) == -1


def test_matches_a_value_worked_out_by_hand() -> None:
    # Observed 1/4 cells one step apart: weight 0.25. Expected weight is 1.75 / 4.
    # a = S S N N, b = S P N N. Observed = 0.25/4 = 0.0625.
    # Expected: a is half S half N, b is 1/4 S, 1/4 P, 1/2 N.
    # .5*(.25*0+.25*.25+.5*1) + .5*(.25*1+.25*.25+.5*0) = 0.4375
    assert weighted_kappa([S, S, N, N], [S, P, N, N]) == pytest.approx(1 - 0.0625 / 0.4375)


def test_a_near_miss_hurts_less_than_a_far_miss() -> None:
    truth = [S, S, P, N, N]
    assert weighted_kappa(truth, [P, S, P, N, N]) > weighted_kappa(truth, [N, S, P, N, N])


def test_no_spread_means_no_answer_rather_than_a_perfect_one() -> None:
    assert weighted_kappa([S, S], [S, S]) is None
    assert weighted_kappa([], []) is None


def test_lists_must_match() -> None:
    with pytest.raises(ValueError):
        weighted_kappa([S], [S, P])


def test_same_every_time() -> None:
    assert same_every_time([[S, S, S], [S, P, S]]) == 0.5
    assert same_every_time([]) is None
