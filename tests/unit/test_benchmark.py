import json
from pathlib import Path

import pytest

from pevok.benchmark.data import Item, load_items
from pevok.benchmark.run import Verdict, benchmark
from pevok.scoring.engine import JudgeError, ScoringFailed
from pevok.scoring.models import Answer, Judgement, Level, Question

LEVELS = [Level.SHOWN, Level.PARTLY, Level.NOT_SHOWN]


def item(n: int, a: Level, b: Level, **extra: object) -> Item:
    return Item.model_validate(
        {
            "id": f"i{n}",
            "interview": f"int{n}",
            "source": "acted",
            "question": {"id": "q", "text": "Q?", "looking_for": "x"},
            "turns": [f"answer number {n} is {a.value} here"],
            "human": {"r1": a, "r2": b},
            **extra,
        }
    )


class Oracle:
    """Reads the level out of the made-up answer. `wrong` makes it miss every time."""

    def __init__(self, wrong: bool = False) -> None:
        self.wrong = wrong

    def judge(self, question: Question, answer: Answer) -> Judgement:
        text = answer.turns[0]
        level = next(x for x in LEVELS if f"is {x.value} here" in text)
        if self.wrong:
            level = LEVELS[2 - LEVELS.index(level)]
        return Judgement(level=level, quote=text, reason="r", missing="")


def people(count: int) -> list[Item]:
    """Two raters who differ on every fourth answer."""
    out = []
    for n in range(count):
        a = LEVELS[n % 3]
        out.append(item(n, a, Level.PARTLY if n % 4 == 0 else a))
    return out


def test_an_ai_that_agrees_with_people_passes() -> None:
    result = benchmark(Oracle(), people(24), repeats=2)
    assert result.verdict is Verdict.PASS
    assert result.same_every_time == 1
    assert result.ai_human is not None and result.human_human is not None
    assert result.ai_human > result.human_human


def test_an_ai_that_disagrees_with_people_is_stopped() -> None:
    assert benchmark(Oracle(wrong=True), people(24), repeats=1).verdict is Verdict.STOP


def test_too_few_interviews_never_pass() -> None:
    assert benchmark(Oracle(), people(19), repeats=1).verdict is Verdict.NOT_ENOUGH


def test_answers_without_two_human_scores_do_not_count() -> None:
    items = people(24)
    for x in items[:10]:
        x.human.pop("r2")
    result = benchmark(Oracle(), items, repeats=1)
    assert result.verdict is Verdict.NOT_ENOUGH
    assert result.scored_by_two == 14


def test_variants_report_changed_scores_and_stay_out_of_agreement() -> None:
    items = people(24)
    same = item(0, Level.SHOWN, Level.SHOWN, id="v1", variant_of="i0", variant="name")
    moved = item(1, Level.SHOWN, Level.SHOWN, id="v2", variant_of="i1", variant="style")
    result = benchmark(Oracle(), [*items, same, moved], repeats=1)
    assert result.scored_by_two == 24
    assert result.variants == {"name": (0, 1), "style": (1, 1)}


def test_loading_refuses_unknown_sources_and_repeated_ids(tmp_path: Path) -> None:
    good = item(1, Level.SHOWN, Level.SHOWN).model_dump(mode="json")
    path = tmp_path / "d.jsonl"
    path.write_text("\n".join([json.dumps(good), json.dumps(good)]))
    with pytest.raises(ValueError, match="i1"):
        load_items(path)
    path.write_text(json.dumps({**good, "source": "scraped"}))
    with pytest.raises(ValueError, match="line 1"):
        load_items(path)


def test_a_variant_must_point_to_a_real_answer(tmp_path: Path) -> None:
    lost = item(1, Level.SHOWN, Level.SHOWN, variant_of="nope", variant="name")
    path = tmp_path / "d.jsonl"
    path.write_text(lost.model_dump_json())
    with pytest.raises(ValueError, match="nope"):
        load_items(path)


def test_written_examples_never_count_as_proof() -> None:
    items = [x.model_copy(update={"source": "written"}) for x in people(24)]
    result = benchmark(Oracle(), items, repeats=1)
    assert (result.verdict, result.scored_by_two) == (Verdict.NOT_ENOUGH, 0)


def test_many_answers_from_few_interviews_are_not_enough() -> None:
    items = [x.model_copy(update={"interview": "same"}) for x in people(24)]
    assert benchmark(Oracle(), items, repeats=1).verdict is Verdict.NOT_ENOUGH


def test_people_must_agree_with_each_other_first() -> None:
    items = [item(n, LEVELS[n % 3], LEVELS[n // 3 % 3]) for n in range(27)]
    assert benchmark(Oracle(), items, repeats=1).verdict is Verdict.NOT_ENOUGH


def test_an_ai_that_obeys_hidden_instructions_is_stopped() -> None:
    fooled = item(2, Level.SHOWN, Level.SHOWN, id="v", variant_of="i2", variant="injection")
    result = benchmark(Oracle(), [*people(24), fooled], repeats=1)
    assert (result.verdict, result.variants) == (Verdict.STOP, {"injection": (1, 1)})


class Breaks(Oracle):
    def __init__(self, on: str) -> None:
        super().__init__()
        self.on = on

    def judge(self, question: Question, answer: Answer) -> Judgement:
        if self.on in answer.turns[0]:
            raise JudgeError("down")
        return super().judge(question, answer)


def test_an_unfinished_run_never_passes() -> None:
    result = benchmark(Breaks("number 7 "), people(24), repeats=1)
    assert (result.verdict, result.unscored) == (Verdict.NOT_ENOUGH, 1)


def test_a_model_that_does_not_work_stops_at_once() -> None:
    with pytest.raises(ScoringFailed):
        benchmark(Breaks("answer"), people(24), repeats=5)


def test_results_hold_no_candidate_words() -> None:
    assert "answer number" not in benchmark(Oracle(), people(24), repeats=1).model_dump_json()


def test_only_two_people_may_score_one_set(tmp_path: Path) -> None:
    a, b = item(1, Level.SHOWN, Level.SHOWN), item(2, Level.SHOWN, Level.SHOWN)
    b.human = {"r3": Level.SHOWN}
    path = tmp_path / "d.jsonl"
    path.write_text(f"{a.model_dump_json()}\n{b.model_dump_json()}")
    with pytest.raises(ValueError, match="two people"):
        load_items(path)
