"""A small web server on this computer, so tests cross a real connection."""

import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, NamedTuple


class Request(NamedTuple):
    path: str
    headers: dict[str, str]
    """Names in small letters."""
    body: str


class Reply(NamedTuple):
    status: int
    body: object
    go_to: str = ""
    """Where a redirect points."""


@contextmanager
def serve(answer: Callable[[Request], Reply]) -> Iterator[str]:
    """Gives its address, without a slash at the end."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            headers = {name.lower(): value for name, value in self.headers.items()}
            reply = answer(Request(self.path, headers, body.decode(errors="replace")))
            sent = json.dumps(reply.body).encode()
            self.send_response(reply.status)
            if reply.go_to:
                self.send_header("Location", reply.go_to)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(sent)))
            self.end_headers()
            self.wfile.write(sent)

        do_GET = do_POST

        def log_message(self, *_: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def reply_from(provider: str, words: str, tokens: tuple[int, int], cut: bool = False) -> Reply:
    """A reply in the form that provider uses."""
    into, out = tokens
    message = {"role": "assistant", "content": words}
    body: dict[str, Any]
    match provider:
        case "anthropic":
            body = {
                "id": "1",
                "type": "message",
                "role": "assistant",
                "model": "m",
                "content": [{"type": "text", "text": words}],
                "stop_reason": "max_tokens" if cut else "end_turn",
                "usage": {"input_tokens": into, "output_tokens": out},
            }
        case "google_genai":
            said = {"role": "model", "parts": [{"text": words}]}
            body = {
                "candidates": [{"content": said, "finishReason": "MAX_TOKENS" if cut else "STOP"}],
                "usageMetadata": {
                    "promptTokenCount": into,
                    "candidatesTokenCount": out,
                    "totalTokenCount": into + out,
                },
            }
        case "ollama":
            body = {
                "model": "m",
                "created_at": "2026-12-28T00:00:00Z",
                "message": message,
                "done": True,
                "done_reason": "length" if cut else "stop",
                "prompt_eval_count": into,
                "eval_count": out,
            }
        case _:
            choice = {"index": 0, "finish_reason": "length" if cut else "stop", "message": message}
            body = {
                "id": "1",
                "object": "chat.completion",
                "created": 0,
                "model": "m",
                "system_fingerprint": None,
                "choices": [choice],
                "usage": {
                    "prompt_tokens": into,
                    "completion_tokens": out,
                    "total_tokens": into + out,
                },
            }
    return Reply(200, body)
