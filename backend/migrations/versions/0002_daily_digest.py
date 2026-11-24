"""Add explicit digest subscriptions and per-day inbox entries."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "profiles",
        sa.Column("digest_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "digests",
        sa.Column("owner", sa.String(160), sa.ForeignKey("profiles.owner", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("mode", sa.String(12), primary_key=True),
        sa.Column("matches", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("digests")
    op.drop_column("profiles", "digest_enabled")
