from contextlib import contextmanager
import asyncio
import os
import socket


@contextmanager
def local_asyncio_wakeup():
    """Let event loops wake worker threads through the local socketpair descriptor."""
    policy = asyncio.get_event_loop_policy()
    left, right = socket.socketpair()
    try:
        try:
            left.send(b"x")
        except PermissionError:

            class PipeWakeupPolicy(asyncio.DefaultEventLoopPolicy):
                def new_event_loop(self):
                    loop = super().new_event_loop()

                    def wakeup():
                        try:
                            if loop._csock is not None:
                                os.write(loop._csock.fileno(), b"\0")
                        except OSError:
                            pass

                    loop._write_to_self = wakeup
                    return loop

            asyncio.set_event_loop_policy(PipeWakeupPolicy())
        yield
    finally:
        asyncio.set_event_loop_policy(policy)
        left.close()
        right.close()


@contextmanager
def isolated_database(url):
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from uuid import uuid4

    from sqlalchemy import create_engine, text
    from campusmatch.cli import migrate
    from campusmatch.db.core import make_engine

    if url.startswith("sqlite"):
        with TemporaryDirectory(prefix="campusmatch-eval-") as name:
            engine = make_engine(f"sqlite:///{Path(name) / 'run.db'}")
            try:
                migrate(engine)
                yield engine
            finally:
                engine.dispose()
        return
    main = make_engine(url)
    schema = "eval_" + uuid4().hex
    try:
        with main.begin() as connection:
            connection.execute(
                text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
            )
            connection.execute(text(f"CREATE SCHEMA {schema}"))
        engine = create_engine(
            url, connect_args={"options": f"-c search_path={schema},public"}
        )
        try:
            migrate(engine, version_schema=schema)
            yield engine
        finally:
            engine.dispose()
            with main.begin() as connection:
                connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
    finally:
        main.dispose()
