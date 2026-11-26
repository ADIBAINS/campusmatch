import json
from dataclasses import replace

import pytest

from campusmatch.ingest.board_config import discover_sources, load_boards, public_boards


def test_live_catalog_enables_boards_and_honors_disables(tmp_path, settings):
    path = tmp_path / "sources.json"
    record = {
        "provider": "ashby",
        "board_id": "example",
        "official_career_url": "https://careers.example.org/",
    }
    path.write_text(json.dumps({"sources": [
        record, record, {"status": "pending", "provider": "ashby", "board_id": "unreviewed"},
        record | {"board_id": "disabled"}, record | {"board_id": "DISABLED", "enabled": False},
    ]}))
    live = {
        "data_mode": "live", "database_url": "postgresql+psycopg://unused@localhost/unused",
        "source_catalog": str(path), "lever_boards": ("from-env",), "ashby_boards": ("disabled",),
    }
    assert dict(public_boards(replace(settings, **live))) == {
        "ashby": ("example", "unreviewed"), "greenhouse": (), "lever": ("from-env",), "lever_eu": (),
    }
    path.write_text(json.dumps({"sources": [record | {"board_id": "../invalid"}]}))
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
    assert not load_boards(catalog)["lever_eu"]
    assert discover_sources(path, catalog, apply=True) == result
    assert load_boards(catalog)["lever_eu"] == ("New-Employer",)
    assert not discover_sources(path, catalog, apply=True)["sources"]
