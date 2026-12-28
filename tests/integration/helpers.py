from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from pevok.db.engine import Sessions
from pevok.db.tables import Interview
from pevok.interviews.access import new_interview
from pevok.interviews.conductor import Plan
from pevok.interviews.run import begin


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
        interview_id, key = await new_interview(db, made or plan(), timedelta(hours=1))
        (await db.get_one(Interview, interview_id)).agreed_at = datetime.now(UTC)
        await begin(db, interview_id)
    return interview_id, key
