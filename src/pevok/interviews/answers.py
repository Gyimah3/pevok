"""Saving what a candidate said, exactly once."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from pevok.db.tables import AnswerMessage, Interview
from pevok.events.log import append


class AnswerRefused(Exception):
    """`code` is safe to show to the candidate's screen."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


async def submit_answer(
    db: AsyncSession, interview_id: UUID, message_id: str, question_id: str, text: str
) -> int:
    """Saves an answer in the caller's transaction and returns its event number.

    Confirm it to the candidate only after that transaction is committed.
    """
    interview = await db.get(Interview, interview_id, with_for_update=True)
    if interview is None:
        raise AnswerRefused("interview_closed")

    earlier = await db.get(AnswerMessage, (interview_id, message_id))
    if earlier is not None:
        if (earlier.question_id, earlier.text) != (question_id, text):
            raise AnswerRefused("message_id_reused")
        return earlier.seq

    if interview.expires_at <= datetime.now(UTC):
        raise AnswerRefused("interview_closed")

    data = {"message_id": message_id, "question_id": question_id, "text": text}
    seq = await append(db, interview_id, "answer", data, "candidate")
    db.add(AnswerMessage(interview_id=interview_id, seq=seq, **data))
    await db.flush()
    return seq
