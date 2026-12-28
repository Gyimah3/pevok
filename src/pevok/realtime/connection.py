"""One candidate's live connection.

It holds nothing that matters: every event is read from the database, so a dropped
connection, a slow phone or a restarted server cannot lose one.
"""

import asyncio
import contextlib
import logging
from typing import Any
from uuid import UUID

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from pevok.core.config import Settings
from pevok.db.engine import Sessions
from pevok.events.log import read_after
from pevok.interviews.access import find_open_interview
from pevok.interviews.answers import AnswerRefused, submit_answer
from pevok.realtime.messages import Hello, SendAnswer
from pevok.realtime.wake import Wake

log = logging.getLogger(__name__)

WRONG_KEY = 4401
NO_HELLO = 4408
SERVER_ERROR = 1011


class Connection:
    def __init__(self, ws: WebSocket, sessions: Sessions, wake: Wake, settings: Settings) -> None:
        self._ws = ws
        self._sessions = sessions
        self._wake = wake
        self._settings = settings
        self._sending = asyncio.Lock()

    async def run(self) -> None:
        origin = self._ws.headers.get("origin")
        if origin is not None and origin not in self._settings.allowed_origins:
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

        await self._send({"type": "ready", "after": hello.after})
        tasks = [
            asyncio.create_task(self._send_events(interview_id, hello.after)),
            asyncio.create_task(self._take_answers(interview_id)),
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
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

    async def _take_answers(self, interview_id: UUID) -> None:
        while True:
            try:
                answer = SendAnswer.model_validate_json(await self._receive())
            except ValidationError:
                await self._send({"type": "error", "code": "bad_message"})
                continue
            try:
                async with self._sessions.begin() as db:
                    seq = await submit_answer(
                        db, interview_id, answer.message_id, answer.question_id, answer.text
                    )
            except AnswerRefused as refused:
                await self._send(
                    {"type": "error", "code": refused.code, "message_id": answer.message_id}
                )
                continue
            # The transaction is committed here, so "saved" is always true.
            await self._send({"type": "saved", "message_id": answer.message_id, "seq": seq})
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
