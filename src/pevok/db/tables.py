"""Every table. After a change, run: make migration name="what changed"."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_N_label)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
    }


class Interview(Base):
    __tablename__ = "interview"
    __table_args__ = (Index("ix_interview_created_at_id", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    key_fingerprint: Mapped[str] = mapped_column(unique=True)
    email: Mapped[str] = mapped_column(index=True)
    """The candidate this interview is for. Their account has the same email."""
    plan: Mapped[dict[str, Any]]
    """The questions as they were when the candidate was invited."""
    progress: Mapped[dict[str, Any]] = mapped_column(default=dict)
    """Where the interview is now. Only `interviews/run.py` changes it."""
    agreed_at: Mapped[datetime | None]
    """When the candidate agreed to an AI interview. It cannot start before that."""
    extra_time: Mapped[bool] = mapped_column(default=False, server_default=false())
    person_asked_at: Mapped[datetime | None]
    """When the candidate asked for a person instead of the AI."""
    last_seen_at: Mapped[datetime | None]
    """The latest sign of life from the candidate's live connection."""
    last_seq: Mapped[int] = mapped_column(default=0)
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    answers: Mapped[list["AnswerMessage"]] = relationship(
        back_populates="interview", lazy="raise", order_by="AnswerMessage.seq", passive_deletes=True
    )


class Event(Base):
    """Everything that happened in an interview, in order. Rows are only ever added."""

    __tablename__ = "event"
    __table_args__ = (CheckConstraint("audience IN ('candidate', 'employer')", name="audience"),)

    interview_id: Mapped[UUID] = mapped_column(
        ForeignKey("interview.id", ondelete="CASCADE"), primary_key=True
    )
    seq: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    kind: Mapped[str]
    data: Mapped[dict[str, Any]]
    audience: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AnswerMessage(Base):
    """One message from a candidate. Its id stops a resend from being saved twice."""

    __tablename__ = "answer_message"

    interview_id: Mapped[UUID] = mapped_column(
        ForeignKey("interview.id", ondelete="CASCADE"), primary_key=True
    )
    message_id: Mapped[str] = mapped_column(primary_key=True)
    turn: Mapped[int]
    question_id: Mapped[str]
    text: Mapped[str]
    seq: Mapped[int]

    interview: Mapped[Interview] = relationship(back_populates="answers", lazy="raise")


class Account(Base):
    """How a candidate signs in. One account serves all interviews for that email."""

    __tablename__ = "account"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    authenticator_salt: Mapped[str]
    """Makes the authenticator secret together with the server's key. Useless on its own."""
    authenticator_at: Mapped[datetime | None]
    """When the first code from the app was right."""
    last_code_step: Mapped[int] = mapped_column(default=0)
    """The time step of the last code used, so nobody can use it again."""
    codes_saved_at: Mapped[datetime | None]
    failures: Mapped[int] = mapped_column(default=0)
    """Wrong sign-ins since the last right one."""
    locked_until: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class BackupCode(Base):
    __tablename__ = "backup_code"

    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    fingerprint: Mapped[str] = mapped_column(primary_key=True)


class Session(Base):
    """A signed-in browser."""

    __tablename__ = "session"

    token_fingerprint: Mapped[str] = mapped_column(primary_key=True)
    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime]


class Job(Base):
    """Slow work, such as asking an AI model, that must survive a crash."""

    __tablename__ = "job"
    __table_args__ = (
        UniqueConstraint("kind", "unique_key"),
        CheckConstraint("status IN ('queued', 'running', 'done', 'dead')", name="status"),
        Index("ix_job_status_ready_at", "status", "ready_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    kind: Mapped[str]
    unique_key: Mapped[str]
    data: Mapped[dict[str, Any]]
    status: Mapped[str] = mapped_column(default="queued")
    ready_at: Mapped[datetime] = mapped_column(server_default=func.now())
    """When a worker may take it. For a running job: when its worker counts as lost."""
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
