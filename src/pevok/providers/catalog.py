"""Provider model lists and the one local download offered by setup."""

import json
import os
import shutil
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
from pydantic import BaseModel

from pevok.providers.chat import PROVIDERS, OwnAI, _other_computer
from pevok.providers.trouble import trouble

SUGGESTED = "qwen3.5:4b"
SIZE = 4_000_000_000


class Catalog(BaseModel):
    models: list[str] = []
    error: str | None = None
    state: str | None = None
    suggested: str | None = None
    size: int | None = None
    memory: int | None = None
    free: int | None = None


def ollama_url() -> str:
    address = os.getenv("OLLAMA_HOST") or "127.0.0.1:11434"
    if "://" not in address:
        address = "http://" + address
        if httpx.URL(address).port is None:
            address += ":11434"
    return address.rstrip("/")


def local_capacity() -> Catalog:
    result = Catalog(state="empty", suggested=SUGGESTED, size=SIZE)
    if _other_computer() or Path("/.dockerenv").exists():
        return result
    try:
        result.memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        path = Path(os.getenv("OLLAMA_MODELS") or Path.home() / ".ollama/models")
        while not path.exists():
            path = path.parent
        result.free = shutil.disk_usage(path).free
        if result.free < SIZE or result.memory < SIZE * 2:
            result.suggested = None
            result.error = "space" if result.free < SIZE else "memory"
    except (AttributeError, ValueError, OSError):
        pass
    return result


async def discover(
    provider: str, key: str, own: OwnAI | None, *, transport: httpx.AsyncBaseTransport | None = None
) -> Catalog:
    if provider not in PROVIDERS:
        return Catalog(error="unknown")
    base = PROVIDERS[provider].url
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    path = "/models"
    if provider == "own":
        if not own:
            return Catalog(error="address")
        base = own.url.rstrip("/")
    elif provider == "ollama":
        base, path, headers = ollama_url(), "/api/tags", {}
    elif provider == "anthropic":
        path = "/v1/models"
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    elif provider == "google_genai":
        path, headers = "/v1beta/models", {"x-goog-api-key": key}
    names: list[str] = []
    params: dict[str, str] = {}
    try:
        async with httpx.AsyncClient(
            transport=transport, trust_env=False, timeout=8, follow_redirects=False
        ) as client:
            if provider == "openrouter":
                # The public model catalog alone cannot validate a key.
                proof = await client.get(f"{base}/key", headers=headers)
                if not proof.is_success:
                    return Catalog(
                        error="key" if proof.status_code in (401, 403) else "unreachable"
                    )
            for _ in range(20):
                response = await client.get(f"{base}{path}", headers=headers, params=params)
                if not response.is_success:
                    return Catalog(
                        error={401: "key", 403: "key", 429: "busy", 400: "key"}.get(
                            response.status_code, "unreachable"
                        )
                    )
                body = response.json()
                if provider == "ollama":
                    names = [item["name"] for item in body["models"]]
                    break
                if provider == "google_genai":
                    names.extend(
                        item["name"].removeprefix("models/")
                        for item in body["models"]
                        if "generateContent" in item.get("supportedGenerationMethods", [])
                    )
                    if not body.get("nextPageToken"):
                        break
                    params = {"pageToken": body["nextPageToken"]}
                else:
                    names.extend(item["id"] for item in body["data"])
                    if provider != "anthropic" or not body.get("has_more"):
                        break
                    params = {"after_id": body["last_id"]}
        models = sorted(
            {
                name
                for name in names
                if isinstance(name, str)
                and name.isprintable()
                and 0 < len(name) <= 199 - len(provider)
                and (not key or key not in name)
            }
        )
        if provider == "ollama" and not models:
            return local_capacity()
        return Catalog(models=models, state="ready")
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError) as error:
        if provider == "ollama":
            installed = not _other_computer() and shutil.which("ollama")
            return Catalog(state="stopped" if installed else "not_found", error="unreachable")
        return Catalog(error=trouble(error))


async def download(
    *, transport: httpx.AsyncBaseTransport | None = None
) -> AsyncIterator[dict[str, int | str]]:
    """Closing the response closes Ollama's pull stream too."""
    try:
        async with httpx.AsyncClient(transport=transport, trust_env=False, timeout=90) as client:
            async with client.stream(
                "POST", ollama_url() + "/api/pull", json={"model": SUGGESTED, "stream": True}
            ) as response:
                if response.status_code == 412:
                    yield {"error": "upgrade"}
                    return
                async for line in response.aiter_lines():
                    item = json.loads(line)
                    if "error" in item or not response.is_success:
                        upgrade = "newer version" in str(item).lower()
                        yield {"error": "upgrade" if upgrade else "download"}
                        return
                    if item.get("status") == "success":
                        yield {"status": "ready"}
                        return
                    yield {
                        "completed": int(item.get("completed", 0)),
                        "total": int(item.get("total", 0)),
                    }
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, OverflowError):
        pass
    yield {"error": "download"}


async def warm(model: str) -> None:
    """Load an installed Ollama model without sending a prompt."""
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=30) as client:
            await client.post(
                ollama_url() + "/api/generate", json={"model": model, "stream": False}
            )
    except httpx.HTTPError:
        pass
