"""Add channel identities, private updates and Telegram jobs in the task queue."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "channel_identities",
        sa.Column("provider", sa.String(24), primary_key=True),
        sa.Column("external_user_id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "owner_id",
            sa.String(160),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("consent_at", sa.BigInteger()),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("conversation_id", sa.String(160)),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("send_after_ms", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "channel_updates",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column(
            "owner_id",
            sa.String(160),
            sa.ForeignKey("channel_identities.owner_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event", sa.JSON(), nullable=False),
        sa.Column("reply", sa.JSON()),
        sa.Column("next_part", sa.Integer(), nullable=False),
        sa.Column("turn_day", sa.Integer()),
    )
    op.create_index("ix_channel_update_owner", "channel_updates", ["owner_id", "id"])
    op.create_table(
        "channel_callbacks",
        sa.Column("id", sa.String(160), primary_key=True),
        sa.Column(
            "owner_id",
            sa.String(160),
            sa.ForeignKey("channel_identities.owner_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )
    op.create_index("ix_channel_callback_owner", "channel_callbacks", ["owner_id"])
    with op.batch_alter_table("tasks") as batch:
        batch.alter_column("job_id", existing_type=sa.String(160), nullable=True)
        batch.alter_column("revision", existing_type=sa.Integer(), nullable=True)
        batch.alter_column("model", existing_type=sa.String(150), nullable=True)
        batch.add_column(sa.Column("telegram_update_id", sa.BigInteger()))
        batch.create_foreign_key(
            "fk_tasks_telegram_update",
            "channel_updates",
            ["telegram_update_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_unique_constraint(
            "uq_tasks_telegram_update", ["telegram_update_id"]
        )


def downgrade():
    tasks = sa.table("tasks", sa.column("telegram_update_id", sa.BigInteger()))
    op.execute(tasks.delete().where(tasks.c.telegram_update_id.is_not(None)))
    with op.batch_alter_table("tasks") as batch:
        batch.drop_constraint("fk_tasks_telegram_update", type_="foreignkey")
        batch.drop_constraint("uq_tasks_telegram_update", type_="unique")
        batch.drop_column("telegram_update_id")
        batch.alter_column("job_id", existing_type=sa.String(160), nullable=False)
        batch.alter_column("revision", existing_type=sa.Integer(), nullable=False)
        batch.alter_column("model", existing_type=sa.String(150), nullable=False)
    op.drop_table("channel_callbacks")
    op.drop_table("channel_updates")
    op.drop_table("channel_identities")
