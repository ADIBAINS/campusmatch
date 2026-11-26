import json
from dataclasses import replace

import pytest

from campusmatch.ingest.board_config import public_boards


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
        "ashby": ("example",), "greenhouse": (), "lever": (),
    }
    path.write_text(json.dumps({"sources": [record | {"approved_uses": ["collection"]}]}))
    with pytest.raises(ValueError, match="SOURCE_CATALOG"):
        replace(settings, **live)
