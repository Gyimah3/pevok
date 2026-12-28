"""A pasted key must never cross a network unencrypted. Origin says how the browser got here."""

import pytest
from starlette.requests import Request

from pevok.api.employer import private_connection

DOCKER = "172.18.0.1"
"""Docker passes on requests from its own address, not from the browser's."""


def request(host: str, client: str, origin: str | None, scheme: str = "http") -> Request:
    headers = [(b"host", host.encode())]
    if origin is not None:
        headers.append((b"origin", origin.encode()))
    return Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": scheme,
            "path": "/",
            "query_string": b"",
            "server": (host, 80),
            "client": (client, 1),
            "headers": headers,
        }
    )


@pytest.mark.parametrize(
    ("host", "client", "origin"),
    [
        ("127.0.0.1:8700", "127.0.0.1", "http://127.0.0.1:8700"),
        ("[::1]:8700", "::1", "http://[::1]:8700"),
        ("127.0.0.1:8700", DOCKER, "http://127.0.0.1:8700"),
        ("localhost:8700", DOCKER, "http://localhost:8700"),
        ("hire.example.com", DOCKER, "https://hire.example.com"),
        ("127.0.0.1:8700", "127.0.0.1", None),
    ],
)
def test_a_key_may_come_from_this_computer_or_over_https(
    host: str, client: str, origin: str | None
) -> None:
    assert private_connection(request(host, client, origin))


@pytest.mark.parametrize(
    ("host", "client", "origin"),
    [
        ("192.168.1.5:8700", "192.168.1.9", "http://192.168.1.5:8700"),
        ("192.168.1.5:8700", DOCKER, "http://192.168.1.5:8700"),
        # A proxy can put its own name in Host. The browser's address still counts.
        ("127.0.0.1:8700", "127.0.0.1", "http://hire.example.com"),
        ("127.0.0.1:8700", "127.0.0.1", "null"),
        ("127.0.0.1:8700", DOCKER, None),
        ("192.168.1.5:8700", "192.168.1.9", None),
    ],
)
def test_a_key_over_plain_http_from_elsewhere_is_refused(
    host: str, client: str, origin: str | None
) -> None:
    assert not private_connection(request(host, client, origin))
