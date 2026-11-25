"""Store the source-provided posting creation timestamp."""

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "job_revisions", sa.Column("source_created_at", sa.BigInteger(), nullable=True)
    )


def downgrade():
    op.drop_column("job_revisions", "source_created_at")
