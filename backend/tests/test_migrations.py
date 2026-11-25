from sqlalchemy import text

from campusmatch.cli import migrate
from campusmatch.db.core import make_engine


def test_0006_preserves_legacy_username_accounts_and_repoints_relations(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'migration.db'}")
    try:
        migrate(engine, "0005")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO sessions (id, expires_at, rate_window, rate_count) "
                    "VALUES ('legacy-owner', 9223372036854775807, 0, 0)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO auth_accounts (username, owner, password_hash) "
                    "VALUES ('legacy_student', 'legacy-owner', :password_hash)"
                ),
                {"password_hash": "a" * 32 + ":" + "b" * 64},
            )
            connection.execute(
                text(
                    "INSERT INTO auth_sessions (id, username, expires_at) "
                    "VALUES ('a' || :suffix, 'legacy_student', 9223372036854775807)"
                ),
                {"suffix": "1" * 32},
            )
            connection.execute(
                text(
                    "INSERT INTO telegram_links (username, code_hash, expires_at) "
                    "VALUES ('legacy_student', :code_hash, 9223372036854775807)"
                ),
                {"code_hash": "c" * 64},
            )

        migrate(engine)
        with engine.connect() as connection:
            account = connection.execute(
                text(
                    "SELECT account_id, username, email, password_hash "
                    "FROM auth_accounts"
                )
            ).mappings().one()
            browser_session = connection.execute(
                text("SELECT account_id FROM auth_sessions")
            ).scalar_one()
            telegram_link = connection.execute(
                text("SELECT account_id, code_hash FROM telegram_links")
            ).mappings().one()
            assert account["account_id"] != account["username"]
            assert account["username"] == "legacy_student"
            assert account["email"] is None
            assert account["password_hash"] == "a" * 32 + ":" + "b" * 64
            assert browser_session == account["account_id"]
            assert telegram_link["account_id"] == account["account_id"]
            assert telegram_link["code_hash"] == "c" * 64
    finally:
        engine.dispose()
