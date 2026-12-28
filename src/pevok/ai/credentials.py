"""The server's key takes precedence. A saved key belongs to one destination only."""

import base64
import hmac
import os

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.core.config import Settings
from pevok.db.tables import ProviderKey
from pevok.providers.chat import PROVIDERS


def server_key(settings: Settings, provider: str) -> str:
    if provider == "own":
        return settings.own_ai_key.get_secret_value() if settings.own_ai_key else ""
    if provider not in PROVIDERS:
        return ""
    return os.getenv(PROVIDERS[provider].setting or "", "")


def _box(settings: Settings, provider: str) -> Fernet:
    destination = settings.own_ai_url if provider == "own" else PROVIDERS[provider].url
    purpose = f"pevok/provider-key/v1/{provider}/{destination}".encode()
    key = hmac.digest(settings.secret_key.encode(), purpose, "sha256")
    return Fernet(base64.urlsafe_b64encode(key))


async def store(db: AsyncSession, settings: Settings, provider: str, key: str | None) -> None:
    if key is None:
        await db.execute(delete(ProviderKey).where(ProviderKey.provider == provider))
        return
    sealed = _box(settings, provider).encrypt(key.encode()).decode()
    row = insert(ProviderKey).values(provider=provider, sealed=sealed)
    await db.execute(
        row.on_conflict_do_update(index_elements=[ProviderKey.provider], set_={"sealed": sealed})
    )


async def saved(db: AsyncSession, settings: Settings) -> dict[str, str]:
    rows = await db.scalars(select(ProviderKey).limit(len(PROVIDERS)))
    keys = {}
    for row in rows:
        if row.provider in PROVIDERS and not server_key(settings, row.provider):
            try:
                keys[row.provider] = _box(settings, row.provider).decrypt(row.sealed).decode()
            except InvalidToken:
                continue
    return keys
