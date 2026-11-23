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
    metadata.create_all(op.get_bind())


def downgrade():
    metadata.drop_all(op.get_bind())
