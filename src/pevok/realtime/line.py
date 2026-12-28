"""What every live connection does the same way, whoever is at the other end."""

import asyncio
import contextlib
import logging
from typing import Any
from urllib.parse import urlsplit

from fastapi import WebSocket, WebSocketDisconnect

from pevok.core.config import Settings
from pevok.db.engine import Sessions

log = logging.getLogger(__name__)

SIGN_IN_FIRST = 4403
NO_HELLO = 4408
SERVER_ERROR = 1011
SIGN_OF_LIFE = 4


class Line:
    def __init__(self, ws: WebSocket, sessions: Sessions, settings: Settings) -> None:
        self._ws = ws
        self._sessions = sessions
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

    async def _talk(self) -> None:
        raise NotImplementedError

    def _from_our_page(self) -> bool:
        origin = self._ws.headers.get("origin")
        if origin is None or origin in self._settings.allowed_origins:
            return True
        return urlsplit(origin).netloc == self._ws.headers.get("host")

    async def _receive(self) -> str | bytes:
        message = await self._ws.receive()
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(message.get("code", 1000))
        content: str | bytes | None = message.get("text")
        return content if content is not None else message.get("bytes") or b""

    async def _send(self, message: dict[str, Any]) -> None:
        async with self._sending:
            await self._ws.send_json(message)


async def until_one_ends(*tasks: asyncio.Task[None]) -> None:
    """Stops the others too, and passes on what went wrong."""
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    for task in done:
        task.result()
