"""How much the AI was used this month. Providers charge by tokens, which are pieces of words."""

from datetime import UTC, date, datetime
from typing import Any, NamedTuple

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, LLMResult
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.db.tables import AiUse

LETTERS_IN_A_TOKEN = 4
"""A rough guess, only for servers that do not report what was used."""


class Used(NamedTuple):
    requests: int
    tokens: int


class Meter(BaseCallbackHandler):
    """Counts what one question to the AI used, also when it fails."""

    run_inline = True

    def __init__(self) -> None:
        self.requests = 0
        self.tokens_in = 0
        self.tokens_out = 0
        self._guess = 0

    def on_chat_model_start(
        self, serialized: dict[str, Any], messages: list[list[BaseMessage]], **_: Any
    ) -> None:
        self.requests += 1
        # Counted now, because a request that times out is often charged too.
        self._guess = sum(len(m.text) for some in messages for m in some) // LETTERS_IN_A_TOKEN
        self.tokens_in += self._guess

    def on_llm_end(self, response: LLMResult, **_: Any) -> None:
        for some in response.generations:
            for made in some:
                if not isinstance(made, ChatGeneration):
                    continue
                said = made.message
                if isinstance(said, AIMessage) and said.usage_metadata:
                    self.tokens_in += said.usage_metadata["input_tokens"] - self._guess
                    self.tokens_out += said.usage_metadata["output_tokens"]
                    self._guess = 0
                else:
                    self.tokens_out += len(said.text) // LETTERS_IN_A_TOKEN


def _month(day: date | None) -> date:
    return (day or datetime.now(UTC).date()).replace(day=1)


async def used(db: AsyncSession, day: date | None = None) -> Used:
    """Everything in the month of that day, or this month."""
    row = await db.execute(
        select(
            func.coalesce(func.sum(AiUse.requests), 0),
            func.coalesce(func.sum(AiUse.tokens_in + AiUse.tokens_out), 0),
        ).where(AiUse.month == _month(day))
    )
    requests, tokens = row.one()
    return Used(int(requests), int(tokens))


async def count(db: AsyncSession, job: str, model: str, meter: Meter) -> None:
    new = insert(AiUse).values(
        month=_month(None),
        job=job,
        model=model,
        requests=meter.requests,
        tokens_in=meter.tokens_in,
        tokens_out=meter.tokens_out,
    )
    await db.execute(
        new.on_conflict_do_update(
            index_elements=[AiUse.month, AiUse.job, AiUse.model],
            set_={
                name: getattr(AiUse, name) + new.excluded[name]
                for name in ("requests", "tokens_in", "tokens_out")
            },
        )
    )
