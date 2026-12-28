"""A web server that speaks the OpenAI format, so tests cross a real connection."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from tests.local_server import Reply, Request, serve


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
        if model != "bad-words" and "LeadDecision" in json.dumps(body):
            words = json.dumps(
                {"evidence": "", "missing": "the cause", "question": "How did you find it?"}
            )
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

    def answer(request: Request) -> Reply:
        key = request.headers.get("authorization", "").removeprefix("Bearer ")
        return Reply(*ai.reply(json.loads(request.body), key))

    with serve(answer) as address:
        ai.url = f"{address}/v1"
        yield ai
