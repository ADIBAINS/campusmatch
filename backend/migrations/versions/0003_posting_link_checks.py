"""Store bounded apply-link observations against a posting revision."""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "posting_link_checks",
        sa.Column("job_id", sa.String(160), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("checked_at", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id", "revision"], ["job_revisions.job_id", "job_revisions.revision"],
            ondelete="CASCADE",
        ),
    )


def downgrade():
    op.drop_table("posting_link_checks")
