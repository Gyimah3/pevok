"""One candidate's live connection.

It holds nothing that matters: every event is read from the database, so a dropped
connection, a slow phone or a restarted server cannot lose one.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable, Coroutine, Sequence
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from pevok.accounts.accounts import SESSION, state
from pevok.core.config import Settings
from pevok.db.engine import Sessions
from pevok.db.tables import Interview
from pevok.events.log import read_after
from pevok.interviews.access import find_open_interview
from pevok.interviews.run import (
    Refused,
    arrive,
    begin,
    end,
    pass_on,
    still_here,
    submit_answer,
)
from pevok.realtime.messages import End, FromCandidate, Hello, PassOn, SendAnswer, Start
from pevok.realtime.wake import Wake

log = logging.getLogger(__name__)

WRONG_KEY = 4401
SIGN_IN_FIRST = 4403
NO_HELLO = 4408
SERVER_ERROR = 1011
SIGN_OF_LIFE = 4


class Connection:
    def __init__(
        self,
        ws: WebSocket,
        sessions: Sessions,
        wake: Wake,
        settings: Settings,
        warm: Callable[[Sequence[str]], Coroutine[Any, Any, None]] | None = None,
    ) -> None:
        self._ws = ws
        self._warm = warm
        self._warming: asyncio.Task[None] | None = None
        self._sessions = sessions
        self._wake = wake
        self._settings = settings
        self._sending = asyncio.Lock()

    async def run(self) -> None:
        if not self._from_our_page():
            await self._ws.close()
            return
        await self._ws.accept()
        try:
            await self._talk()
        except WebSocketDisconnect:
            pass
        except Exception:
            log.exception("Live connection failed")
            with contextlib.suppress(RuntimeError, WebSocketDisconnect):
                await self._ws.close(SERVER_ERROR)

    def _from_our_page(self) -> bool:
        origin = self._ws.headers.get("origin")
        if origin is None or origin in self._settings.allowed_origins:
            return True
        return urlsplit(origin).netloc == self._ws.headers.get("host")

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
            email = (await db.get_one(Interview, interview_id)).email
            if await state(db, "candidate", email, self._ws.cookies.get(SESSION)) != (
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
            asyncio.create_task(self._send_events(interview_id, hello.after)),
            asyncio.create_task(self._listen(interview_id)),
            asyncio.create_task(self._still_here(interview_id)),
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            if self._warming:
                tasks.append(self._warming)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        for task in done:
            task.result()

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

    async def _listen(self, interview_id: UUID) -> None:
        while True:
            try:
                message = FromCandidate.validate_json(await self._receive())
            except ValidationError:
                await self._send({"type": "error", "code": "bad_message"})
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

    async def _receive(self) -> str | bytes:
        message = await self._ws.receive()
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(message.get("code", 1000))
        content: str | bytes | None = message.get("text")
        return content if content is not None else message.get("bytes") or b""

    async def _send(self, message: dict[str, Any]) -> None:
        async with self._sending:
            await self._ws.send_json(message)
