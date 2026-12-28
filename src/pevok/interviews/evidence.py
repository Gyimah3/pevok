"""Finds the candidate's own words behind something an AI says they said.

An AI often tidies a quote: it drops an "um", or writes "kept" for "keep". Refusing those would
punish people who hesitate. So we look for nearly the same words, and keep only what was said.
"""

import re
from difflib import SequenceMatcher

MOST_POINTS = 6
CLOSE = 0.8
"""How many of the quoted words must really be there, in the same order."""

_SOUNDS = frozenset({"um", "umm", "uh", "uhm", "er", "erm", "ah", "hmm", "mm"})
_NOT = frozenset({"not", "never", "no", "t", "nunca", "nicht", "nie", "pas", "jamais"})
"""A dropped "not" turns the meaning around. The "t" is what is left of "didn't"."""
# Chinese and Japanese put no spaces between words, so each sign counts as one.
_WORD = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]|[^\W_\u3040-\u30ff\u3400-\u9fff]+")


def points(text: str) -> tuple[str, ...]:
    """What the employer is looking for: one point on each line, or between semicolons."""
    found: list[str] = []
    for part in re.split(r"[\n;]+", text):
        point = part.strip().lstrip("-*•").strip()
        if point and point not in found:
            found.append(point)
    return tuple(found[:MOST_POINTS])


def _words(text: str) -> list[tuple[str, int, int]]:
    return [
        (m.group().casefold(), m.start(), m.end())
        for m in _WORD.finditer(text)
        if m.group().casefold() not in _SOUNDS
    ]


def locate(quote: str, answer: str) -> tuple[int, int] | None:
    """Where the answer says this, or None. The text there is always the person's own."""
    wanted = [w for w, _, _ in _words(quote)]
    said = _words(answer)
    if not wanted or not said:
        return None
    spoken = [w for w, _, _ in said]
    size = len(wanted)
    for i in range(len(spoken) - size + 1):
        if spoken[i : i + size] == wanted:
            return said[i][1], said[i + size - 1][2]
    # Room for a few words the AI left out, not for words picked from all over the answer.
    room = size + max(2, size // 3)
    known = set(wanted)
    best: tuple[int, int, int] | None = None
    for i, word in enumerate(spoken):
        if word not in known:
            continue
        window = spoken[i : i + room]
        if sum(w in known for w in window) < CLOSE * size:
            continue
        if any(w in _NOT and w not in known for w in window[:size]):
            continue
        blocks = SequenceMatcher(None, wanted, window, autojunk=False).get_matching_blocks()
        same = sum(b.size for b in blocks)
        if same >= CLOSE * size and (best is None or same > best[0]):
            last = max(b.b + b.size for b in blocks if b.size)
            best = (same, i, i + last - 1)
            if same == size:
                break
    return None if best is None else (said[best[1]][1], said[best[2]][2])
