"""count AI use, and let candidates agree to a backup AI"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b41c7e05d9a2"
down_revision = "ef0a94bcd30b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_use",
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("job", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("requests", sa.BigInteger(), nullable=False),
        sa.Column("tokens_in", sa.BigInteger(), nullable=False),
        sa.Column("tokens_out", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("month", "job", "model", name=op.f("pk_ai_use")),
    )
    # One name becomes a list with that name. Nobody's agreement gets wider.
    op.alter_column(
        "interview",
        "agreed_ai",
        type_=postgresql.ARRAY(sa.String()),
        postgresql_using="array_remove(ARRAY[agreed_ai], NULL)",
        nullable=False,
        server_default="{}",
    )


def downgrade() -> None:
    # The older version stops at settings it does not know.
    op.execute("UPDATE company_setting SET chosen = chosen - 'backup' - 'month_tokens'")
    op.alter_column("interview", "agreed_ai", server_default=None, nullable=True)
    op.alter_column(
        "interview", "agreed_ai", type_=sa.String(), postgresql_using="agreed_ai[1]"
    )
    op.drop_table("ai_use")
