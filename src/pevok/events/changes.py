"""The change log: who did what. Rows are only ever added.

It stays after a candidate is deleted, so it never holds a candidate's name, email or words.
"""

from typing import Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from pevok.db.tables import Change

CANDIDATE = "candidate"
PEVOK = "Pevok"

Action = Literal[
    "interview_made",
    "questions_changed",
    "interview_deleted",
    "invited",
    "new_link",
    "link_ended",
    "person_arranged",
    "moved_forward",
    "not_now",
    "exported",
    "candidate_deleted",
    "settings_changed",
    "watched",
    "hint_sent",
]


def note(
    db: AsyncSession, by: str, action: Action, subject: UUID | None = None, about: str = ""
) -> None:
    """Saved together with the change itself, in the caller's transaction."""
    db.add(Change(by=by, action=action, subject_id=subject, about=about))
