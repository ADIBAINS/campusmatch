import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "apply_link_checks",
        sa.Column("job_id", sa.String(160), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("checked_at", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id", "revision"],
            ["job_revisions.job_id", "job_revisions.revision"],
            ondelete="CASCADE",
        ),
    )


def downgrade():
    op.drop_table("apply_link_checks")
