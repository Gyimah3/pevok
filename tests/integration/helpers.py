import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.core.keys import fingerprint
from pevok.db.engine import Sessions
from pevok.db.tables import Account, Interview, Job, Session
from pevok.interviews.access import new_interview
from pevok.interviews.conductor import Plan
from pevok.interviews.run import begin

EMAIL = "sam@example.com"
TOKEN = "session-for-tests"
COOKIE = {"Cookie": f"pevok_session={TOKEN}"}


async def settled(sessions: Sessions) -> None:
    """Waits until the server's worker has nothing left to do now."""
    due = or_(Job.status == "running", and_(Job.status == "queued", Job.ready_at <= func.now()))
    async with asyncio.timeout(10):
        while True:
            async with sessions() as db:
                if await db.scalar(select(func.count()).select_from(Job).where(due)) == 0:
                    return
            await asyncio.sleep(0.05)


async def sign_in_test_browser(db: AsyncSession) -> None:
    """An account that finished every step, signed in with COOKIE."""
    now = datetime.now(UTC)
    account = Account(
        id=uuid4(),
        side="candidate",
        email=EMAIL,
        password_hash="none",
        authenticator_salt="none",
        authenticator_at=now,
        codes_saved_at=now,
    )
    db.add(account)
    await db.flush()
    db.add(
        Session(
            token_fingerprint=fingerprint(TOKEN),
            account_id=account.id,
            expires_at=now + timedelta(hours=1),
        )
    )


def plan(*questions: dict[str, Any], seconds: int = 600, follow_ups: int = 0) -> Plan:
    return Plan.model_validate(
        {
            "title": "Engineer",
            "company": "Acme",
            "seconds": seconds,
            "questions": [
                {
                    "id": f"q{n}",
                    "text": f"Question {n}?",
                    "looking_for": f"secret aim {n}",
                    "seconds": 60,
                    "max_follow_ups": follow_ups,
                    **row,
                }
                for n, row in enumerate(questions or ({}, {}, {}), start=1)
            ],
        }
    )


async def begun(sessions: Sessions, made: Plan | None = None) -> tuple[UUID, str]:
    async with sessions.begin() as db:
        interview_id, key = await new_interview(db, made or plan(), timedelta(hours=1), EMAIL)
        (await db.get_one(Interview, interview_id)).agreed_at = datetime.now(UTC)
        await sign_in_test_browser(db)
        await begin(db, interview_id)
    return interview_id, key
