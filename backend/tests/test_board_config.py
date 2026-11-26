import json
from dataclasses import replace

import pytest

from campusmatch.ingest.board_config import discover_sources, public_boards


def test_live_catalog_replaces_manual_allowlists_and_skips_pending(tmp_path, settings):
    path = tmp_path / "sources.json"
    record = {
        "provider": "ashby",
        "board_id": "example",
        "official_career_url": "https://careers.example.org/",
        "approved_uses": ["collection", "public_display"],
        "approved_by": "fixture reviewer",
        "reviewed_at": "2026-11-26",
        "status": "approved",
    }
    path.write_text(json.dumps({"sources": [
        record, record, {"status": "pending", "provider": "ashby", "board_id": "unreviewed"},
        record | {"board_id": "disabled"}, record | {"board_id": "disabled", "status": "disabled"},
    ]}))
    live = {
        "data_mode": "live", "database_url": "postgresql+psycopg://unused@localhost/unused",
        "source_catalog": str(path), "lever_boards": ("from-env",),
    }
    assert dict(public_boards(replace(settings, **live))) == {
        "ashby": ("example",), "greenhouse": (), "lever": (), "lever_eu": (),
    }
    path.write_text(json.dumps({"sources": [record | {"approved_uses": ["collection"]}]}))
    with pytest.raises(ValueError, match="SOURCE_CATALOG"):
        replace(settings, **live)


def test_discovery_stages_only_new_supported_boards(tmp_path):
    path = tmp_path / "boards.csv"
    path.write_text(
        "employer_name,board_url\n"
        "New employer,https://jobs.eu.lever.co/New-Employer/known-job?tracking=1\n"
        "Duplicate,https://jobs.eu.lever.co/new-employer\n"
        "Lookalike,https://jobs.eu.lever.co.example.org/unsafe\n"
        "Previously reviewed,https://jobs.ashbyhq.com/Existing\n"
    )
    catalog = tmp_path / "sources.json"
    catalog.write_text(json.dumps({"sources": [{"provider": "ashby", "board_id": "existing"}]}))
    result = discover_sources(path, catalog)
    assert result["rejected_rows"] == [4]
    source, = result["sources"]
    assert source["provider"] == "lever_eu"
    assert source["board_id"] == "New-Employer"
    assert source["official_career_url"] == "https://jobs.eu.lever.co/New-Employer"
    assert source["status"] == "pending" and source["approved_uses"] == []
