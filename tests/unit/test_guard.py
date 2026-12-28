"""The guard in tests/conftest.py."""

import httpx
import pytest


async def test_a_test_cannot_reach_another_computer() -> None:
    with pytest.raises(httpx.ConnectError, match="A test tried to reach"):
        httpx.get("https://nowhere.invalid")
    async with httpx.AsyncClient() as client:
        with pytest.raises(httpx.ConnectError, match="A test tried to reach"):
            await client.get("https://nowhere.invalid")
