"""let a person watch an interview while it goes on"""

import sqlalchemy as sa
from alembic import op

revision = "c92f0a6be417"
down_revision = "a65d13728ec2"
branch_labels = None
depends_on = None

GOING_ON = sa.text("finished_at IS NULL AND agreed_at IS NOT NULL")


def upgrade() -> None:
    op.create_table(
        "watcher",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("interview_id", sa.Uuid(), nullable=False),
        sa.Column("account", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["interview_id"],
            ["interview.id"],
            name=op.f("fk_watcher_interview_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_watcher")),
    )
    op.create_index(op.f("ix_watcher_interview_id"), "watcher", ["interview_id"])
    op.create_index(
        "ix_interview_going_on", "interview", ["created_at"], postgresql_where=GOING_ON
    )


def downgrade() -> None:
    # The older version stops at settings it does not know.
    op.execute("UPDATE interview SET plan = plan - 'watch'")
    op.execute("UPDATE template SET draft = draft - 'watch'")
    op.drop_index("ix_interview_going_on", table_name="interview", postgresql_where=GOING_ON)
    op.drop_table("watcher")
