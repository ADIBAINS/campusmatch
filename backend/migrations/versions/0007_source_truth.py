"""Separate revision source fields, classifications and employer quotes."""

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("job_revisions", sa.Column("source_fields", sa.JSON(), nullable=True))
    op.add_column("job_revisions", sa.Column("board_fields", sa.JSON(), nullable=True))
    op.add_column(
        "job_revisions", sa.Column("technical_status", sa.String(20), nullable=True)
    )
    op.add_column(
        "evidence",
        sa.Column(
            "source_kind",
            sa.String(24),
            nullable=False,
            server_default="legacy_unknown",
        ),
    )
    op.execute(
        """
        UPDATE job_revisions
        SET technical_status = CASE
            WHEN EXISTS (
                SELECT 1 FROM evidence
                WHERE evidence.job_id = job_revisions.job_id
                  AND evidence.revision = job_revisions.revision
                  AND evidence.field = 'discipline'
            ) THEN 'technical'
            ELSE 'uncertain'
        END
        """
    )
    op.execute(
        """
        UPDATE evidence
        SET source_kind = 'employer_quote'
        WHERE field <> 'discipline'
          AND EXISTS (
              SELECT 1
              FROM jobs JOIN sources ON sources.id = jobs.source_id
              WHERE jobs.id = evidence.job_id
                AND sources.mode = 'fixture'
          )
        """
    )


def downgrade():
    op.drop_column("evidence", "source_kind")
    op.drop_column("job_revisions", "technical_status")
    op.drop_column("job_revisions", "board_fields")
    op.drop_column("job_revisions", "source_fields")
