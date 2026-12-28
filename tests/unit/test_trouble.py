"""Every AI company words its errors differently. We need to know what to do about them."""

import pytest

from pevok.providers.trouble import CannotOpen, Trouble, trouble


class ApiError(Exception):
    def __init__(self, status: int, words: str = "", field: str = "status_code") -> None:
        super().__init__(words)
        setattr(self, field, status)


class APIConnectionError(Exception):
    pass


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ApiError(401), Trouble.KEY),
        (ApiError(403), Trouble.KEY),
        (ApiError(400, "API key not valid. Please pass a valid API key."), Trouble.KEY),
        (ApiError(404), Trouble.MODEL),
        (ApiError(402), Trouble.MONEY),
        (ApiError(429, "You exceeded your quota: insufficient_quota"), Trouble.MONEY),
        (ApiError(400, "Your credit balance is too low"), Trouble.MONEY),
        (ApiError(429, "Rate limit reached"), Trouble.BUSY),
        (ApiError(529), Trouble.BUSY),
        (ApiError(503, field="code"), Trouble.BUSY),
        (ApiError(400, "response_format is not supported"), Trouble.FORMAT),
        (ValueError("not JSON"), Trouble.FORMAT),
        (CannotOpen("no key"), Trouble.KEY),
        (TimeoutError(), Trouble.UNREACHABLE),
        (ConnectionRefusedError(), Trouble.UNREACHABLE),
        (APIConnectionError(), Trouble.UNREACHABLE),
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
