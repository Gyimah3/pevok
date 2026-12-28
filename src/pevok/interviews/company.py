"""What the company chose for every interview: how it starts, which AI, how long it is kept."""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.core.config import Settings
from pevok.core.text import Storable
from pevok.db.tables import CompanySetting
from pevok.events.changes import note

ONLY_ROW = 1


class Choices(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company: Annotated[Storable, Field(max_length=200)] = ""
    minutes: int = Field(default=30, ge=5, le=240)
    follow_ups: int = Field(default=1, ge=0, le=3)
    level: int = Field(default=1, ge=0, le=2)
    keep_days: int | None = Field(default=None, ge=1, le=3650)
    """New invitations only. People already invited keep what they were told."""
    model: Annotated[Storable, Field(max_length=200, pattern=r"^\w+:\S+$")] | None = None
    """The AI for follow-ups, as provider:model. None means no AI."""

    @property
    def ai(self) -> str | None:
        """The provider, which is what candidates are told."""
        return self.model.partition(":")[0] if self.model else None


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
