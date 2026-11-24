from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url


def epoch(value=None):
    return int((value or datetime.now(UTC)).timestamp())


def utc(value):
    return datetime.fromtimestamp(value, UTC).isoformat()


@contextmanager
def write_transaction(engine):
    with engine.begin() as connection:
        if connection.dialect.name == "sqlite":
            connection.execute(text("BEGIN IMMEDIATE"))
        yield connection


def make_engine(url):
    parsed = make_url(url)
    # Managed Postgres providers supply a standard URL. Use the installed psycopg driver.
    if parsed.drivername in {"postgresql", "postgres"}:
        parsed = parsed.set(drivername="postgresql+psycopg")
    if parsed.get_backend_name() == "sqlite":
        if parsed.database and parsed.database != ":memory:":
            Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            url, connect_args={"check_same_thread": False, "timeout": 15}
        )

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA journal_mode=WAL")

        return engine
    return create_engine(parsed, pool_pre_ping=True, connect_args={"connect_timeout": 5})
