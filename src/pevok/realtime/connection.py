"""One candidate's live connection.

It holds nothing that matters: every event is read from the database, so a dropped
connection, a slow phone or a restarted server cannot lose one.
"""

import asyncio
import contextlib
from collections.abc import Callable, Coroutine, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import WebSocket
from pydantic import ValidationError

from pevok.accounts.accounts import SESSION, state
from pevok.core.config import Settings
from pevok.db.engine import Sessions
from pevok.db.tables import Interview
from pevok.events.log import read_after
from pevok.interviews.access import find_open_interview
from pevok.interviews.conductor import Plan
from pevok.interviews.run import (
    Refused,
    arrive,
    begin,
    end,
    pass_on,
    still_here,
    submit_answer,
)
from pevok.interviews.watch import watchers
from pevok.realtime.line import NO_HELLO, SIGN_IN_FIRST, SIGN_OF_LIFE, Line, until_one_ends
from pevok.realtime.messages import End, FromCandidate, Hello, NowTyping, PassOn, SendAnswer, Start
from pevok.realtime.wake import Typing, Wake

WRONG_KEY = 4401


class Connection(Line):
    def __init__(
        self,
        ws: WebSocket,
        sessions: Sessions,
        wake: Wake,
        typing: Typing,
        settings: Settings,
        warm: Callable[[Sequence[str]], Coroutine[Any, Any, None]] | None = None,
    ) -> None:
        super().__init__(ws, sessions, settings)
        self._warm = warm
        self._warming: asyncio.Task[None] | None = None
        self._wake = wake
        self._typing = typing

    async def _still_here(self, interview_id: UUID) -> None:
        while True:
            await asyncio.sleep(SIGN_OF_LIFE)
            async with self._sessions.begin() as db:
                await still_here(db, interview_id)

    async def _talk(self) -> None:
        try:
            async with asyncio.timeout(self._settings.hello_seconds):
                hello = Hello.model_validate_json(await self._receive())
        except (TimeoutError, ValidationError):
            await self._ws.close(NO_HELLO)
            return
        async with self._sessions() as db:
            interview_id = await find_open_interview(db, hello.key)
            if interview_id is None:
                await self._ws.close(WRONG_KEY)
                return
            row = await db.get_one(Interview, interview_id)
            told = Plan.model_validate(row.plan).watch
            if await state(db, "candidate", row.email, self._ws.cookies.get(SESSION)) != (
                "ready",
                True,
            ):
                await self._ws.close(SIGN_IN_FIRST)
                return

        async with self._sessions.begin() as db:
            now = await arrive(db, interview_id)
        await self._send(
            {
                "type": "ready",
                "after": hello.after,
                "now": datetime.now(UTC).isoformat(),
                "turn": now.turn if now else None,
                "left": now.left if now else None,
            }
        )
        tasks = [
            self._send_events(interview_id, hello.after),
            self._listen(interview_id, told),
            self._still_here(interview_id),
        ]
        if told:
            tasks.append(self._send_sign(interview_id))
        try:
            await until_one_ends(*map(asyncio.create_task, tasks))
        finally:
            if self._warming:
                self._warming.cancel()
                await asyncio.gather(self._warming, return_exceptions=True)

    async def _send_sign(self, interview_id: UUID) -> None:
        """Who is watching, first and again whenever it changes."""
        before = None
        with self._wake.listen(interview_id) as bell:
            while True:
                bell.clear()
                async with self._sessions() as db:
                    now = await watchers(db, interview_id)
                if now != before:
                    names = list(dict.fromkeys(name for _, name in now))
                    await self._send({"type": "watched", "by": names})
                    before = now
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(bell.wait(), self._settings.poll_seconds)

    async def _send_events(self, interview_id: UUID, after: int) -> None:
        with self._wake.listen(interview_id) as bell:
            while True:
                # Clear before reading, so an event saved during the read rings again.
                bell.clear()
                async with self._sessions() as db:
                    events = await read_after(db, interview_id, after, "candidate")
                for event in events:
                    await self._send(
                        {
                            "type": "event",
                            "seq": event.seq,
                            "kind": event.kind,
                            "data": event.data,
                            "at": event.created_at.isoformat(),
                        }
                    )
                    after = event.seq
                if not events:
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(bell.wait(), self._settings.poll_seconds)

    async def _listen(self, interview_id: UUID, told: bool) -> None:
        while True:
            try:
                message = FromCandidate.validate_json(await self._receive())
            except ValidationError:
                await self._send({"type": "error", "code": "bad_message"})
                continue
            if isinstance(message, NowTyping):
                if told:
                    self._typing.pass_on(interview_id, message.turn, message.text)
                continue
            about = {"message_id": message.message_id} if isinstance(message, SendAnswer) else {}
            try:
                async with self._sessions.begin() as db:
                    match message:
                        case Start():
                            await begin(db, interview_id)
                            if self._warm and not self._warming:
                                agreed = (await db.get_one(Interview, interview_id)).agreed_ai
                        case PassOn():
                            await pass_on(db, interview_id, message.turn)
                        case End():
                            await end(db, interview_id)
                        case SendAnswer():
                            seq = await submit_answer(
                                db, interview_id, message.message_id, message.turn, message.text
                            )
            except Refused as refused:
                await self._send({"type": "error", "code": refused.code, **about})
                continue
            # The transaction is committed here, so "saved" is always true.
            if isinstance(message, Start) and self._warm and not self._warming:
                self._warming = asyncio.create_task(self._warm(agreed))
            if isinstance(message, SendAnswer):
                await self._send({"type": "saved", "seq": seq, **about})
            self._wake.ring(interview_id)
