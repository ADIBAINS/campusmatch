"""Run the existing browser suite in a fresh fixture namespace."""

import os
import subprocess

from sqlalchemy import text

from campusmatch.ingest.fixtures import seed
from campusmatch.settings import Settings
from evals.support import isolated_database


def main():
    with isolated_database(Settings().database_url) as engine:
        seed(engine)
        env = dict(
            os.environ, DATABASE_URL=engine.url.render_as_string(hide_password=False)
        )
        if engine.dialect.name == "postgresql":
            with engine.connect() as connection:
                schema = connection.scalar(text("select current_schema()"))
            env["PGOPTIONS"] = f"-c search_path={schema},public"
        subprocess.run(["bash", "scripts/browser-gate.sh"], env=env, check=True)


if __name__ == "__main__":
    main()
