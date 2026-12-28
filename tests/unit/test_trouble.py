"""Every AI company words its errors differently. We need to know what to do about them."""

from typing import Any

import httpx
import pytest

from pevok.providers.trouble import CannotOpen, Trouble, everyones, trouble


class ApiError(Exception):
    def __init__(
        self, status: int, words: str = "", field: str = "status_code", code: str = ""
    ) -> None:
        super().__init__(words)
        self.body: dict[str, Any] = {"error": {"message": words, "code": code}}
        setattr(self, field, status)


class GoogleError(ApiError):
    """Google gives the reason in a list, beside its words."""

    def __init__(self, words: str, reason: str) -> None:
        super().__init__(400, words, "code")
        details = [{"@type": "Help"}, "odd", {"@type": "ErrorInfo", "reason": reason}]
        self.body = {"error": {"message": words, "code": 400, "details": details}}


class APIConnectionError(Exception):
    pass


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ApiError(401), Trouble.KEY),
        (ApiError(403), Trouble.KEY),
        (ApiError(400, "API key not valid. Please pass a valid API key."), Trouble.KEY),
        (ApiError(400, "API Key not found. Please pass a valid API key."), Trouble.KEY),
        (GoogleError("New words", "API_KEY_INVALID"), Trouble.KEY),
        (GoogleError("He said: API_KEY_INVALID", "BAD_IMAGE"), Trouble.FORMAT),
        (ApiError(404), Trouble.MODEL),
        (ApiError(402), Trouble.MONEY),
        (ApiError(429, code="insufficient_quota"), Trouble.MONEY),
        (ApiError(429, "Not active", code="billing_not_active"), Trouble.MONEY),
        (ApiError(429, "He said: billing_not_active"), Trouble.BUSY),
        (ApiError(400, "Your credit balance is too low"), Trouble.MONEY),
        (ApiError(429, "Rate limit reached"), Trouble.BUSY),
        (ApiError(429, "He said: insufficient_quota"), Trouble.BUSY),
        (ApiError(529), Trouble.BUSY),
        (ApiError(503, field="code"), Trouble.BUSY),
        (ApiError(400, "response_format is not supported"), Trouble.FORMAT),
        (ValueError("not JSON"), Trouble.FORMAT),
        (CannotOpen("no key"), Trouble.KEY),
        (TimeoutError(), Trouble.UNREACHABLE),
        (ConnectionRefusedError(), Trouble.UNREACHABLE),
        (APIConnectionError(), Trouble.UNREACHABLE),
        (httpx.ReadError("Cut off"), Trouble.UNREACHABLE),
        (httpx.RemoteProtocolError("Cut off"), Trouble.UNREACHABLE),
        (RuntimeError("?"), Trouble.UNKNOWN),
    ],
)
def test_errors_are_sorted_by_what_to_do(error: Exception, expected: Trouble) -> None:
    assert trouble(error) is expected


def test_a_reply_that_never_came_is_not_a_bad_reply() -> None:
    outside = ValueError("nothing to read")
    outside.__cause__ = ConnectionResetError()
    assert trouble(outside) is Trouble.UNREACHABLE


def test_the_reason_can_be_inside_another_error() -> None:
    outside = RuntimeError("Error calling the model")
    outside.__cause__ = ApiError(401)
    assert trouble(outside) is Trouble.KEY
    outside.__cause__ = outside  # A loop must not hang.
    assert trouble(outside) is Trouble.UNKNOWN


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ApiError(401), True),
        (ApiError(503), True),
        (TimeoutError(), True),
        (ApiError(400, "API key not valid"), False),
        (ApiError(400, "is not a valid model ID"), False),
        (ApiError(403), False),
        (ValueError("not JSON"), False),
        (RuntimeError("?"), False),
    ],
)
def test_what_one_candidates_words_can_cause_is_not_everyones_trouble(
    error: Exception, expected: bool
) -> None:
    assert everyones(error) is expected
