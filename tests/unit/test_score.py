import pytest

from pevok.scoring.engine import ScoringFailed, score_answer
from pevok.scoring.models import Answer, Judgement, Level, Question

Q = Question(id="q1", text="Tell me about a bug.", looking_for="How they narrowed it down")
A = Answer(
    question_id="q1", turns=["It took three days.", "I halved the date range until I found it."]
)
GOOD = Judgement(
    level=Level.SHOWN, quote="I halved the date range", reason="A clear method.", missing=""
)


class Script:
    """A judge that replays prepared replies, so tests need no AI."""

    def __init__(self, *replies: Judgement | Exception) -> None:
        self.replies = list(replies)
        self.calls = 0

    def judge(self, question: Question, answer: Answer) -> Judgement:
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def reply(level: Level, quote: str = "I halved the date range") -> Judgement:
    return Judgement(level=level, quote=quote, reason="r", missing="m")


def test_three_matching_votes_need_no_person() -> None:
    score = score_answer(Script(GOOD, GOOD, GOOD), Q, A)
    assert (score.level, score.quote, score.needs_review) == (Level.SHOWN, GOOD.quote, False)
    assert score.votes == [Level.SHOWN] * 3


def test_disagreement_takes_the_majority_and_asks_a_person() -> None:
    score = score_answer(Script(GOOD, reply(Level.PARTLY), reply(Level.PARTLY)), Q, A)
    assert score.level is Level.PARTLY
    assert score.needs_review


def test_three_different_votes_give_no_score() -> None:
    votes = Script(GOOD, reply(Level.PARTLY), reply(Level.NOT_SHOWN, ""))
    score = score_answer(votes, Q, A)
    assert score.level is Level.NO_PROOF
    assert score.needs_review


@pytest.mark.parametrize(
    "quote", ["", "   ", "I used the memory graph", "the", "It took ... found it"]
)
def test_a_quote_that_is_missing_invented_or_tiny_is_no_proof(quote: str) -> None:
    bad = reply(Level.SHOWN, quote)
    score = score_answer(Script(bad, bad, bad), Q, A)
    assert score.level is Level.NO_PROOF
    assert score.quote == ""


def test_quote_may_differ_only_in_case_spacing_and_quote_marks() -> None:
    answer = Answer(question_id="q1", turns=["I said:  “it’s slow”, and showed   the numbers."])
    vote = reply(Level.SHOWN, 'i said: "it\'s slow", and showed the numbers')
    assert score_answer(Script(vote, vote, vote), Q, answer).level is Level.SHOWN


def test_a_quote_cannot_join_two_separate_turns() -> None:
    vote = reply(Level.SHOWN, "It took three days. I halved the date range")
    assert score_answer(Script(vote, vote, vote), Q, A).level is Level.NO_PROOF


def test_not_shown_needs_no_quote() -> None:
    vote = reply(Level.NOT_SHOWN, "")
    assert score_answer(Script(vote, vote, vote), Q, A).level is Level.NOT_SHOWN


@pytest.mark.parametrize("status", ["not_asked", "skipped"])
def test_unasked_and_skipped_questions_never_reach_the_ai(status: str) -> None:
    judge = Script()
    score = score_answer(judge, Q, Answer(question_id="q1", turns=[], status=status))
    assert (score.level, score.needs_review, judge.calls) == (Level(status), False, 0)


def test_an_empty_answer_is_no_proof_without_calling_the_ai() -> None:
    judge = Script()
    score = score_answer(judge, Q, Answer(question_id="q1", turns=["  "]))
    assert (score.level, judge.calls) == (Level.NO_PROOF, 0)


def test_one_failed_vote_is_kept_for_a_person_to_check() -> None:
    score = score_answer(Script(GOOD, TimeoutError(), GOOD), Q, A)
    assert score.level is Level.SHOWN
    assert score.needs_review
    assert score.failed_votes == 1


def test_mostly_failed_votes_raise_instead_of_guessing() -> None:
    with pytest.raises(ScoringFailed):
        score_answer(Script(GOOD, TimeoutError(), TimeoutError()), Q, A)


def test_our_own_bugs_are_not_hidden_as_failed_votes() -> None:
    with pytest.raises(TypeError):
        score_answer(Script(GOOD, TypeError("bug"), GOOD), Q, A)


def test_answer_must_belong_to_the_question() -> None:
    with pytest.raises(ValueError, match="q2"):
        score_answer(Script(), Q, Answer(question_id="q2", turns=["x"]))


def test_hidden_characters_do_not_break_a_real_quote() -> None:
    answer = Answer(question_id="q1", turns=["I hal\u200bved the date range"])
    assert score_answer(Script(GOOD, GOOD, GOOD), Q, answer).level is Level.SHOWN
