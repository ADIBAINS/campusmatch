"""Add persistent accounts, browser credentials and one-time Telegram links."""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "auth_accounts",
        sa.Column("username", sa.String(32), primary_key=True),
        sa.Column(
            "owner",
            sa.String(160),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("password_hash", sa.String(128), nullable=False),
    )
    account = "auth_accounts.username"
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.String(160), primary_key=True),
        sa.Column(
            "username",
            sa.String(32),
            sa.ForeignKey(account, ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )
    op.create_index("ix_auth_session_username", "auth_sessions", ["username"])
    op.create_table(
        "auth_attempts",
        sa.Column("bucket", sa.String(64), primary_key=True),
        sa.Column("window", sa.BigInteger(), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
    )
    op.create_table(
        "telegram_links",
        sa.Column(
            "username",
            sa.String(32),
            sa.ForeignKey(account, ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("telegram_links")
    op.drop_table("auth_attempts")
    op.drop_table("auth_sessions")
    op.drop_table("auth_accounts")
