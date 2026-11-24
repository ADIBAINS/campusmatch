from alembic import context

from campusmatch.db.core import make_engine
from campusmatch.db.schema import metadata
from campusmatch.settings import Settings


def migrate():
    supplied = context.config.attributes.get("connection")
    if supplied is not None:
        context.configure(
            connection=supplied,
            target_metadata=metadata,
            version_table_schema=context.config.attributes.get("version_schema"),
        )
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = make_engine(Settings().database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


migrate()
