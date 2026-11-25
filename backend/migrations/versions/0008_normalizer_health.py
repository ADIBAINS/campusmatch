"""Track normalizer revisions and worker health."""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "job_revisions",
        sa.Column(
            "normalizer_version",
            sa.String(length=32),
            nullable=False,
            server_default="legacy",
        ),
    )
    op.create_table(
        "worker_heartbeats",
        sa.Column("service", sa.String(length=24), primary_key=True),
        sa.Column("build_revision", sa.String(length=64), nullable=False),
        sa.Column("normalizer_version", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.BigInteger(), nullable=False),
        sa.Column("heartbeat_at", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("worker_heartbeats")
    op.drop_column("job_revisions", "normalizer_version")
