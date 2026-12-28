"""What the company chose for every interview: how it starts, which AI, how long it is kept."""

import hashlib
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.core.config import Settings
from pevok.core.text import Storable
from pevok.db.tables import CompanyLogo, CompanySetting
from pevok.events.changes import note

ONLY_ROW = 1
Model = Annotated[Storable, Field(max_length=200, pattern=r"^\w+:\S+$")]


class Choices(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company: Annotated[Storable, Field(max_length=200)] = ""
    minutes: int = Field(default=30, ge=5, le=240)
    follow_ups: int = Field(default=1, ge=0, le=3)
    level: int = Field(default=1, ge=0, le=2)
    keep_days: int | None = Field(default=None, ge=1, le=3650)
    """New invitations only. People already invited keep what they were told."""
    model: Model | None = None
    """The AI for follow-ups, as provider:model. None means no AI."""
    backup: Model | None = None
    """Takes over when that one fails."""
    month_tokens: int | None = Field(default=None, ge=1_000, le=1_000_000_000_000)
    """The AI stops for the rest of the month after this many. None means no limit."""

    @property
    def models(self) -> list[str]:
        """The AI, then its backup. Without an AI there is no backup either."""
        if self.model is None:
            return []
        return list(dict.fromkeys(m for m in (self.model, self.backup) if m))


async def choices(db: AsyncSession, settings: Settings) -> Choices:
    """What was chosen on the page. Anything never chosen there comes from the server's settings."""
    row = await db.get(CompanySetting, ONLY_ROW)
    start = {"keep_days": settings.keep_days, "model": settings.model}
    return Choices.model_validate(start | (row.chosen if row else {}))


async def choose(db: AsyncSession, given: Choices, by: str) -> None:
    """Saves only what was sent, so two people changing different things both succeed."""
    new: dict[str, Any] = given.model_dump(exclude_unset=True)
    row = insert(CompanySetting).values(id=ONLY_ROW, chosen=new)
    await db.execute(
        row.on_conflict_do_update(
            index_elements=[CompanySetting.id],
            set_={"chosen": CompanySetting.chosen.op("||")(row.excluded.chosen)},
        )
    )
    note(db, by, "settings_changed")


async def logo(db: AsyncSession) -> str | None:
    """The fingerprint of the logo, without reading the picture."""
    found: str | None = await db.scalar(select(CompanyLogo.fingerprint))
    return found


async def logo_for(db: AsyncSession, company: str, chosen: Choices) -> str | None:
    """An interview can be for another company, and then this logo would be wrong."""
    same = company.strip().casefold() == chosen.company.strip().casefold()
    return await logo(db) if same else None


async def logo_picture(db: AsyncSession, fingerprint: str) -> bytes | None:
    found: bytes | None = await db.scalar(
        select(CompanyLogo.picture).where(CompanyLogo.fingerprint == fingerprint)
    )
    return found


async def set_logo(db: AsyncSession, picture: bytes | None, by: str) -> None:
    if picture is None:
        await db.execute(delete(CompanyLogo))
    else:
        new = {"fingerprint": hashlib.sha256(picture).hexdigest(), "picture": picture}
        await db.execute(
            insert(CompanyLogo)
            .values(id=ONLY_ROW, **new)
            .on_conflict_do_update(index_elements=[CompanyLogo.id], set_=new)
        )
    note(db, by, "settings_changed")
