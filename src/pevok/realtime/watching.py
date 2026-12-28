"""The live connection of a person who watches one interview.

It sends the whole view again when something was saved, so a dropped line can miss nothing.
Words the candidate has not sent yet pass straight through and are kept nowhere.
"""

import asyncio
import contextlib
import logging
from uuid import UUID

from fastapi import WebSocket
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from pevok.accounts.accounts import EMPLOYER_SESSION, name_of, signed_in_as
from pevok.core.config import Settings
from pevok.db.engine import Sessions
from pevok.db.tables import Interview
from pevok.interviews.hiring import record_of
from pevok.interviews.run import Refused
from pevok.interviews.watch import start_watching, still_watching, stop_watching, view_of
from pevok.realtime.line import NO_HELLO, SIGN_IN_FIRST, SIGN_OF_LIFE, Line, until_one_ends
from pevok.realtime.messages import Watch
from pevok.realtime.wake import Typing, Wake

log = logging.getLogger(__name__)

NOT_HERE = 4404
NOT_TOLD = 4409


class Watching(Line):
    def __init__(
        self, ws: WebSocket, sessions: Sessions, wake: Wake, typing: Typing, settings: Settings
    ) -> None:
        super().__init__(ws, sessions, settings)
        self._wake = wake
        self._typing = typing

    async def _talk(self) -> None:
        try:
            async with asyncio.timeout(self._settings.hello_seconds):
                interview_id = Watch.model_validate_json(await self._receive()).interview
        except (TimeoutError, ValidationError):
            await self._ws.close(NO_HELLO)
            return
        by = await self._who()
        if by is None:
            await self._ws.close(SIGN_IN_FIRST)
            return
        try:
            async with self._sessions.begin() as db:
                # Only the first name: enough for the candidate to know a person is there.
                first = (await name_of(db, "employer", by)).split()[:1]
                watcher = await start_watching(db, interview_id, by, "".join(first))
        except Refused as refused:
            await self._ws.close(NOT_TOLD if refused.code == "not_told" else NOT_HERE)
            return
        self._wake.ring(interview_id)
        try:
            await until_one_ends(
                asyncio.create_task(self._send_view(interview_id)),
                asyncio.create_task(self._send_typing(interview_id)),
                asyncio.create_task(self._still_here(watcher)),
                asyncio.create_task(self._listen()),
            )
        finally:
            # If this fails, the sign goes away by itself a few seconds later.
            with contextlib.suppress(SQLAlchemyError, OSError):
                async with self._sessions.begin() as db:
                    await stop_watching(db, watcher)
            self._wake.ring(interview_id)

    async def _who(self) -> str | None:
        async with self._sessions() as db:
            token = self._ws.cookies.get(EMPLOYER_SESSION)
            found = await signed_in_as(db, "employer", token)
        return found[0] if found and found[1] == "ready" else None

    async def _still_here(self, watcher: UUID) -> None:
        """Stops when they sign out, or when the candidate no longer sees the sign."""
        while True:
            await asyncio.sleep(SIGN_OF_LIFE)
            if await self._who() is None:
                await self._ws.close(SIGN_IN_FIRST)
                return
            async with self._sessions.begin() as db:
                if not await still_watching(db, watcher):
                    return
            # The page counts on this to notice a line that died without a word.
            await self._send({"type": "here"})

    async def _listen(self) -> None:
        """A watcher has nothing to say here. Reading notices when they leave."""
        while True:
            await self._receive()

    async def _send_view(self, interview_id: UUID) -> None:
        before = None
        with self._wake.listen(interview_id) as bell:
            while True:
                bell.clear()
                async with self._sessions() as db:
                    row = await db.get(Interview, interview_id)
                    if row is None:
                        await self._ws.close(NOT_HERE)
                        return
                    now = (await db.execute(select(func.clock_timestamp()))).scalar_one()
                    quick = view_of(row, [], now)
                    # asked_at moves when time is given back, without a new event.
                    seen = (
                        row.last_seq,
                        row.progress.get("asked_at"),
                        quick.online,
                        quick.asked_for_person,
                        quick.no_hint,
                    )
                    view = None
                    if seen != before:
                        view = view_of(row, await record_of(db, interview_id), now)
                if view:
                    await self._send(view.model_dump(mode="json"))
                    before = seen
                    if view.finished:
                        await self._ws.close()
                        return
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(bell.wait(), self._settings.poll_seconds)

    async def _send_typing(self, interview_id: UUID) -> None:
        with self._typing.listen(interview_id) as words:
            while True:
                turn, text = await words.get()
                await self._send({"type": "typing", "turn": turn, "text": text})
