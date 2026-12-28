"""A web server that speaks the OpenAI format, so tests cross a real connection."""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class FakeAI:
    """A model called wrong-key, no-credit or bad-words fails in that way. Others answer."""

    def __init__(self) -> None:
        self.url = ""
        self.asked: list[tuple[str, str]] = []
        """The model and the key of every request."""
        self.bodies: list[str] = []

    def reply(self, body: dict[str, Any], key: str) -> tuple[int, dict[str, Any]]:
        model = body["model"]
        self.asked.append((model, key))
        self.bodies.append(json.dumps(body))
        if model == "wrong-key":
            return 401, {"error": {"message": f"Incorrect API key provided: {key}"}}
        if model == "no-credit":
            return 402, {"error": {"message": "Pay first"}}
        words = "Hm." if model == "bad-words" else json.dumps({"ask": True, "question": "Why?"})
        return 200, {
            "id": "1",
            "object": "chat.completion",
            "created": 0,
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": words},
                }
            ],
            "usage": None
            if model == "counts-nothing"
            else {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
        }


@contextmanager
def fake_ai() -> Iterator[FakeAI]:
    ai = FakeAI()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            key = self.headers.get("Authorization", "").removeprefix("Bearer ")
            status, answer = ai.reply(body, key)
            sent = json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(sent)))
            self.end_headers()
            self.wfile.write(sent)

        def log_message(self, *_: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    ai.url = f"http://127.0.0.1:{server.server_port}/v1"
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    try:
        yield ai
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
