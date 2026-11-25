from dataclasses import replace
import os

import pytest

from campusmatch.ingest.fixtures import seed
from campusmatch.settings import Settings
from evals.support import isolated_database, local_asyncio_wakeup


@pytest.fixture
def settings():
    return replace(
        Settings(),
        database_url=os.getenv("TEST_DATABASE_URL") or "sqlite:///:memory:",
        data_mode="fixture",
        agent_mode="fixture",
        embedding_mode="off",
        ranker="keyword",
        secure_cookie=False,
        trace=True,
        resend_api_key="",
        resend_from_email="",
    )


@pytest.fixture
def database(settings):
    with isolated_database(settings.database_url) as engine:
        yield engine


@pytest.fixture
def seeded(database):
    seed(database)
    return database


@pytest.fixture(scope="session", autouse=True)
def async_wakeup():
    with local_asyncio_wakeup():
        yield
