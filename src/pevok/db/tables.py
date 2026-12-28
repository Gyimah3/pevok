"""Every table. After a change, run: make migration name="what changed"."""

from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    String,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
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
        list[str]: ARRAY(String),
    }


class Template(Base):
    """Questions an employer prepares. Every invitation gets its own copy of them."""

    __tablename__ = "template"
    __table_args__ = (Index("ix_template_created_at_id", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    draft: Mapped[dict[str, Any]]
    version: Mapped[int] = mapped_column(default=1)
    """Goes up with every save, so two people cannot overwrite each other unseen."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Interview(Base):
    """One candidate's interview, from the invitation to the decision."""

    __tablename__ = "interview"
    __table_args__ = (
        Index("ix_interview_created_at_id", "created_at", "id"),
        Index("ix_interview_template_id_created_at_id", "template_id", "created_at", "id"),
        Index(
            "ix_interview_to_review",
            "created_at",
            "id",
            postgresql_where=text("finished_at IS NOT NULL AND forward IS NULL"),
        ),
        Index(
            "ix_interview_requests",
            "created_at",
            postgresql_where=text(
                "(person_asked_at IS NOT NULL AND person_arranged_at IS NULL)"
                " OR link_asked_at IS NOT NULL"
            ),
        ),
        Index(
            "ix_interview_finished_at",
            "finished_at",
            postgresql_where=text("finished_at IS NOT NULL"),
        ),
        Index(
            "ix_interview_going_on",
            "created_at",
            postgresql_where=text("finished_at IS NULL AND agreed_at IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    key_fingerprint: Mapped[str] = mapped_column(unique=True)
    template_id: Mapped[UUID | None] = mapped_column(ForeignKey("template.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(default="", server_default="")
    email: Mapped[str] = mapped_column(index=True)
    """The candidate this interview is for. Their account has the same email."""
    plan: Mapped[dict[str, Any]]
    """The questions as they were when the candidate was invited."""
    progress: Mapped[dict[str, Any]] = mapped_column(default=dict)
    """Where the interview is now. Only `interviews/run.py` changes it."""
    agreed_at: Mapped[datetime | None]
    """When the candidate agreed to an AI interview. It cannot start before that."""
    agreed_ai: Mapped[list[str]] = mapped_column(default=list, server_default="{}")
    """The companies whose AI they agreed to. Their answers go to no other."""
    extra_time: Mapped[bool] = mapped_column(default=False, server_default=false())
    person_asked_at: Mapped[datetime | None]
    """When the candidate asked for a person instead of the AI."""
    person_arranged_at: Mapped[datetime | None]
    link_asked_at: Mapped[datetime | None]
    """When the candidate asked for a new link. Empty again once they have one."""
    last_seen_at: Mapped[datetime | None]
    """The latest sign of life from the candidate's live connection."""
    keep_days: Mapped[int | None]
    """Delete this long after the end. The candidate was told, so it never changes."""
    finished_at: Mapped[datetime | None]
    forward: Mapped[bool | None]
    """The employer's decision. Empty until a person decides."""
    decision_message: Mapped[str] = mapped_column(default="", server_default="")
    decided_at: Mapped[datetime | None]
    decided_by: Mapped[str | None]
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


class Watcher(Base):
    """Someone who watches an interview now. The row goes away when they stop."""

    __tablename__ = "watcher"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    interview_id: Mapped[UUID] = mapped_column(
        ForeignKey("interview.id", ondelete="CASCADE"), index=True
    )
    account: Mapped[str]
    name: Mapped[str]
    """The first name the candidate sees. It may be empty."""
    last_seen_at: Mapped[datetime]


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
    """How someone signs in. A candidate has one account for all interviews for that email."""

    __tablename__ = "account"
    __table_args__ = (
        UniqueConstraint("side", "email"),
        CheckConstraint("side IN ('candidate', 'employer', 'practice')", name="side"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    side: Mapped[str]
    """The same email can have an account on each side. Neither opens the other side."""
    email: Mapped[str]
    name: Mapped[str] = mapped_column(default="", server_default="")
    password_hash: Mapped[str]
    authenticator_salt: Mapped[str]
    """Makes the authenticator secret together with the server's key. Useless on its own."""
    next_salt: Mapped[str | None]
    """For a new phone. It takes over once the new app shows a right code."""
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
    device: Mapped[str] = mapped_column(default="", server_default="")
    """Such as "Chrome on Mac", so people can spot a sign-in that is not theirs."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]


class Change(Base):
    """One line of the change log. It outlives what it is about, so it has no foreign key."""

    __tablename__ = "change"
    __table_args__ = (Index("ix_change_subject_id_id", "subject_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    by: Mapped[str]
    """An employer's email, `candidate`, `command line`, or `Pevok` itself."""
    action: Mapped[str]
    subject_id: Mapped[UUID | None]
    about: Mapped[str] = mapped_column(default="")
    """The interview's title or an employer's email. Never anything about a candidate."""


class EmployerInvite(Base):
    """A private link that lets one person create an employer account."""

    __tablename__ = "employer_invite"

    email: Mapped[str] = mapped_column(primary_key=True)
    key_fingerprint: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]


class Practice(Base):
    """One practice interview. Only the person who takes it can read it."""

    __tablename__ = "practice"
    __table_args__ = (
        Index("ix_practice_account_id_created_at_id", "account_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"))
    title: Mapped[str]
    level: Mapped[int]
    real: Mapped[bool]
    """Like the real one: one try for each question, no pauses, and the clock ends it."""
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    """As they were at the start, so a later version of Pevok cannot change them."""
    at: Mapped[int] = mapped_column(default=0)
    """The open question, counted from 0."""
    draft: Mapped[str] = mapped_column(default="")
    seconds: Mapped[int]
    used: Mapped[float] = mapped_column(default=0)
    seen_at: Mapped[datetime | None]
    """The clock last counted then. Empty while it stands still."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]

    answers: Mapped[list["PracticeAnswer"]] = relationship(
        lazy="raise", order_by="PracticeAnswer.at", passive_deletes=True
    )


class PracticeAnswer(Base):
    """One try at one question. Its id stops a resend from being saved twice."""

    __tablename__ = "practice_answer"

    practice_id: Mapped[UUID] = mapped_column(
        ForeignKey("practice.id", ondelete="CASCADE"), primary_key=True
    )
    message_id: Mapped[str] = mapped_column(primary_key=True)
    number: Mapped[int]
    question_id: Mapped[str]
    text: Mapped[str]
    at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())


class SavedAnswer(Base):
    """An answer someone keeps to learn from. It outlives the practice it came from."""

    __tablename__ = "saved_answer"
    __table_args__ = (
        UniqueConstraint("account_id", "message_id"),
        Index("ix_saved_answer_account_id_created_at_id", "account_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"))
    message_id: Mapped[str]
    question_id: Mapped[str]
    question: Mapped[str]
    kind: Mapped[str]
    skill: Mapped[str]
    text: Mapped[str]
    note: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CompanySetting(Base):
    """The one row with what the company chose on the settings page."""

    __tablename__ = "company_setting"
    __table_args__ = (CheckConstraint("id = 1", name="only_one"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    chosen: Mapped[dict[str, Any]]


class AiUse(Base):
    """What each AI model was used for in a month. It holds no candidate's words."""

    __tablename__ = "ai_use"

    month: Mapped[date] = mapped_column(primary_key=True)
    """Its first day."""
    job: Mapped[str] = mapped_column(primary_key=True)
    model: Mapped[str] = mapped_column(primary_key=True)
    requests: Mapped[int] = mapped_column(BigInteger)
    tokens_in: Mapped[int] = mapped_column(BigInteger)
    tokens_out: Mapped[int] = mapped_column(BigInteger)


class CompanyLogo(Base):
    """The one picture candidates see beside the company's name."""

    __tablename__ = "company_logo"
    __table_args__ = (CheckConstraint("id = 1", name="only_one"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    fingerprint: Mapped[str]
    picture: Mapped[bytes]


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


class ProviderKey(Base):
    __tablename__ = "provider_key"
    provider: Mapped[str] = mapped_column(primary_key=True)
    sealed: Mapped[str]
