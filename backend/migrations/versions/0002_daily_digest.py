"""Opt-in daily digests owned by the browser session."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = depends_on = None


def upgrade():
    op.add_column(
        "profiles",
        sa.Column(
            "digest_enabled", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.create_table(
        "digests",
        sa.Column(
            "owner",
            sa.String(160),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("day", sa.Integer(), primary_key=True),
        sa.Column("matches", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("digests")
    op.drop_column("profiles", "digest_enabled")
