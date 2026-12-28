"""Tells connections in this process that an interview has something new."""

import asyncio
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID


class Wake:
    """Only a hint to look sooner. Missing one costs a short wait, never an event."""

    def __init__(self) -> None:
        self._waiting: defaultdict[UUID, set[asyncio.Event]] = defaultdict(set)

    @contextmanager
    def listen(self, interview_id: UUID) -> Iterator[asyncio.Event]:
        bell = asyncio.Event()
        self._waiting[interview_id].add(bell)
        try:
            yield bell
        finally:
            self._waiting[interview_id].discard(bell)
            if not self._waiting[interview_id]:
                del self._waiting[interview_id]

    def ring(self, interview_id: UUID) -> None:
        for bell in self._waiting.get(interview_id, ()):
            bell.set()


class Typing:
    """Hands over words the candidate has not sent yet. Nothing is kept, not even for a moment.

    It works inside one process. With several servers, a watcher on another one sees each answer
    once it is saved, and the candidate sees the sign all the same.
    """

    def __init__(self) -> None:
        self._watching: defaultdict[UUID, set[asyncio.Queue[tuple[int, str]]]] = defaultdict(set)

    @contextmanager
    def listen(self, interview_id: UUID) -> Iterator[asyncio.Queue[tuple[int, str]]]:
        words: asyncio.Queue[tuple[int, str]] = asyncio.Queue(maxsize=1)
        self._watching[interview_id].add(words)
        try:
            yield words
        finally:
            self._watching[interview_id].discard(words)
            if not self._watching[interview_id]:
                del self._watching[interview_id]

    def pass_on(self, interview_id: UUID, turn: int, text: str) -> None:
        """Only the newest words matter, so a slow watcher skips the older ones."""
        for words in self._watching.get(interview_id, ()):
            while not words.empty():
                words.get_nowait()
            words.put_nowait((turn, text))
