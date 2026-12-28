"""Turns three AI opinions into one score that a person can check."""

import unicodedata
from collections import Counter
from typing import Protocol

from pevok.scoring.models import Answer, Judgement, Level, Question, Score
from pevok.scoring.text import visible

VOTES = 3
MIN_QUOTE_WORDS = 3
_QUOTE_MARKS = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})


class JudgeError(Exception):
    """The AI could not give a usable opinion this time."""


class ScoringFailed(Exception):
    """Too few usable opinions to score the answer."""


class Judge(Protocol):
    def judge(self, question: Question, answer: Answer) -> Judgement: ...


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFC", visible(text)).translate(_QUOTE_MARKS)
    return " ".join(text.casefold().split())


def quote_is_real(quote: str, turns: list[str]) -> bool:
    """True when the candidate said these words, in this order, in a single turn."""
    words = _plain(quote)
    if len(words.split()) < MIN_QUOTE_WORDS:
        return False
    return any(_on_word_edges(words, _plain(turn)) for turn in turns)


def _on_word_edges(words: str, turn: str) -> bool:
    start = turn.find(words)
    while start != -1:
        end = start + len(words)
        before = start == 0 or not (turn[start - 1].isalnum() and words[0].isalnum())
        after = end == len(turn) or not (turn[end].isalnum() and words[-1].isalnum())
        if before and after:
            return True
        start = turn.find(words, start + 1)
    return False


def _checked(vote: Judgement, turns: list[str]) -> Level:
    if vote.level is Level.NOT_SHOWN or quote_is_real(vote.quote, turns):
        return vote.level
    return Level.NO_PROOF


def score_answer(judge: Judge, question: Question, answer: Answer) -> Score:
    if answer.question_id != question.id:
        raise ValueError(f"Answer is for {answer.question_id}, not {question.id}")
    if answer.status != "answered":
        return Score(question_id=question.id, level=Level(answer.status))
    if not any(turn.strip() for turn in answer.turns):
        return Score(question_id=question.id, level=Level.NO_PROOF)

    votes: list[tuple[Level, Judgement]] = []
    problem: Exception | None = None
    for _ in range(VOTES):
        try:
            vote = judge.judge(question, answer)
        except (JudgeError, TimeoutError) as error:
            problem = error
            continue
        votes.append((_checked(vote, answer.turns), vote))

    failed = VOTES - len(votes)
    if len(votes) < 2:
        raise ScoringFailed(f"{failed} of {VOTES} votes failed for {question.id}") from problem

    levels = [level for level, _ in votes]
    level, count = Counter(levels).most_common(1)[0]
    if count < 2:
        return Score(
            question_id=question.id,
            level=Level.NO_PROOF,
            votes=levels,
            failed_votes=failed,
            needs_review=True,
        )
    chosen = next(vote for voted, vote in votes if voted is level)
    proven = level in (Level.SHOWN, Level.PARTLY)
    return Score(
        question_id=question.id,
        level=level,
        quote=chosen.quote if proven else "",
        reason=chosen.reason if level is not Level.NO_PROOF else "",
        missing=chosen.missing if level is not Level.NO_PROOF else "",
        votes=levels,
        failed_votes=failed,
        needs_review=failed > 0 or count < len(votes),
    )
