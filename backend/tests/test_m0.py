import json
from urllib.parse import urlparse

from sqlalchemy import func, select

from campusmatch.db.core import epoch
from campusmatch.db.schema import evidence, jobs, metadata, revisions
from campusmatch.ingest.fixtures import seed
from campusmatch.settings import FIXTURE_TIME, ROOT


def test_double_seed_and_evidence(database):
    def counts():
        with database.connect() as connection:
            return {
                table.name: connection.scalar(select(func.count()).select_from(table))
                for table in metadata.tables.values()
            }

    assert seed(database) == 9
    first = counts()
    assert seed(database) == 9
    assert first == counts()
    assert first["jobs"] == first["job_revisions"] == 9
    with database.connect() as connection:
        assert set(connection.scalars(select(jobs.c.id))) == set("ABCDEFGHI")
        for row in connection.execute(select(revisions)):
            assert urlparse(row.url).hostname == "example.org"
            assert row.created_at == epoch(FIXTURE_TIME) - (72 * 3600 if row.job_id == "H" else 0)
            spans = connection.execute(
                select(evidence).where(evidence.c.job_id == row.job_id)
            ).all()
            assert spans
            for span in spans:
                assert row.text[span.start : span.end] == span.quote


def test_authored_corpus_is_pinned_and_has_unique_cases():
    corpus = json.loads((ROOT / "evals/corpora/conversations.json").read_text())
    assert len(corpus) >= 10
    assert len({case["id"] for case in corpus}) == len(corpus)
