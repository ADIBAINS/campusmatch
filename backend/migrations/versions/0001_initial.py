from pathlib import Path
from runpy import run_path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

metadata = run_path(str(Path(__file__).parent.parent.joinpath("schema_v1.py")))[
    "metadata"
]


def upgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # Alembic owns the version check. PostgreSQL's search path can expose other
    # schemas with tables of the same name, but this revision creates its own.
    metadata.create_all(op.get_bind(), checkfirst=False)


def downgrade():
    metadata.drop_all(op.get_bind())
