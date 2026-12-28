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
