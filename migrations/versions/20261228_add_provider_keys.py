"""Keep provider keys sealed separately from company choices."""

import sqlalchemy as sa
from alembic import op

revision = "a65d13728ec2"
down_revision = "b41c7e05d9a2"


def upgrade() -> None:
    op.create_table(
        "provider_key",
        sa.Column("provider", sa.String(), primary_key=True),
        sa.Column("sealed", sa.String(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("provider_key")
