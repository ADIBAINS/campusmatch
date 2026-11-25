"""Move account relations to stable IDs and prepare single-use email tokens."""

from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    accounts = connection.execute(
        sa.text("SELECT username, owner, password_hash FROM auth_accounts")
    ).mappings().all()
    sessions = connection.execute(
        sa.text("SELECT id, username, expires_at FROM auth_sessions")
    ).mappings().all()
    links = connection.execute(
        sa.text("SELECT username, code_hash, expires_at FROM telegram_links")
    ).mappings().all()

    account_ids = {row["username"]: uuid4().hex for row in accounts}
    op.drop_table("auth_sessions")
    op.drop_table("telegram_links")
    op.drop_table("auth_accounts")

    op.create_table(
        "auth_accounts",
        sa.Column("account_id", sa.String(32), primary_key=True),
        sa.Column("username", sa.String(32), unique=True),
        sa.Column("email", sa.String(254), unique=True),
        sa.Column("email_verified_at", sa.BigInteger()),
        sa.Column(
            "owner",
            sa.String(160),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("password_hash", sa.String(128), nullable=False),
    )
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.String(160), primary_key=True),
        sa.Column(
            "account_id",
            sa.String(32),
            sa.ForeignKey("auth_accounts.account_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )
    op.create_index("ix_auth_session_account_id", "auth_sessions", ["account_id"])
    op.create_table(
        "telegram_links",
        sa.Column(
            "account_id",
            sa.String(32),
            sa.ForeignKey("auth_accounts.account_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "auth_tokens",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column(
            "account_id",
            sa.String(32),
            sa.ForeignKey("auth_accounts.account_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("purpose", sa.String(32), nullable=False),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )
    op.add_column(
        "profiles",
        sa.Column("digest_email", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "email_digest_deliveries",
        sa.Column(
            "owner",
            sa.String(160),
            sa.ForeignKey("profiles.owner", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("mode", sa.String(12), primary_key=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("sent_at", sa.BigInteger()),
    )

    account_rows = [
        {
            "account_id": account_ids[row["username"]],
            "username": row["username"],
            "email": None,
            "email_verified_at": None,
            "owner": row["owner"],
            "password_hash": row["password_hash"],
        }
        for row in accounts
    ]
    session_rows = [
        {
            "id": row["id"],
            "account_id": account_ids[row["username"]],
            "expires_at": row["expires_at"],
        }
        for row in sessions
    ]
    link_rows = [
        {
            "account_id": account_ids[row["username"]],
            "code_hash": row["code_hash"],
            "expires_at": row["expires_at"],
        }
        for row in links
    ]
    if account_rows:
        connection.execute(sa.text(
            "INSERT INTO auth_accounts "
            "(account_id, username, email, email_verified_at, owner, password_hash) "
            "VALUES (:account_id, :username, :email, :email_verified_at, :owner, :password_hash)"
        ), account_rows)
    if session_rows:
        connection.execute(sa.text(
            "INSERT INTO auth_sessions (id, account_id, expires_at) "
            "VALUES (:id, :account_id, :expires_at)"
        ), session_rows)
    if link_rows:
        connection.execute(sa.text(
            "INSERT INTO telegram_links (account_id, code_hash, expires_at) "
            "VALUES (:account_id, :code_hash, :expires_at)"
        ), link_rows)


def downgrade():
    connection = op.get_bind()
    accounts = connection.execute(
        sa.text("SELECT username, owner, password_hash FROM auth_accounts")
    ).mappings().all()
    sessions = connection.execute(
        sa.text(
            "SELECT auth_sessions.id, auth_accounts.username, auth_sessions.expires_at "
            "FROM auth_sessions JOIN auth_accounts "
            "ON auth_sessions.account_id = auth_accounts.account_id"
        )
    ).mappings().all()
    links = connection.execute(
        sa.text(
            "SELECT auth_accounts.username, telegram_links.code_hash, telegram_links.expires_at "
            "FROM telegram_links JOIN auth_accounts "
            "ON telegram_links.account_id = auth_accounts.account_id"
        )
    ).mappings().all()
    if any(row["username"] is None for row in accounts):
        raise RuntimeError("Cannot downgrade email-only accounts to username identities")

    op.drop_table("email_digest_deliveries")
    op.drop_column("profiles", "digest_email")
    op.drop_table("auth_tokens")
    op.drop_table("auth_sessions")
    op.drop_table("telegram_links")
    op.drop_table("auth_accounts")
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
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.String(160), primary_key=True),
        sa.Column(
            "username",
            sa.String(32),
            sa.ForeignKey("auth_accounts.username", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )
    op.create_index("ix_auth_session_username", "auth_sessions", ["username"])
    op.create_table(
        "telegram_links",
        sa.Column(
            "username",
            sa.String(32),
            sa.ForeignKey("auth_accounts.username", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )
    if accounts:
        connection.execute(sa.text(
            "INSERT INTO auth_accounts (username, owner, password_hash) "
            "VALUES (:username, :owner, :password_hash)"
        ), [dict(row) for row in accounts])
    if sessions:
        connection.execute(sa.text(
            "INSERT INTO auth_sessions (id, username, expires_at) "
            "VALUES (:id, :username, :expires_at)"
        ), [dict(row) for row in sessions])
    if links:
        connection.execute(sa.text(
            "INSERT INTO telegram_links (username, code_hash, expires_at) "
            "VALUES (:username, :code_hash, :expires_at)"
        ), [dict(row) for row in links])
