# Names are copied from approved entries in the public source register.
REVIEWED_COMPANY_NAMES = {
    ("lever", "omnidesigntech"): "Omni Design Technologies",
    ("lever", "hevodata"): "Hevo Data",
    ("lever", "merklescience"): "Merkle Science",
    ("lever", "drivetrain"): "Drivetrain",
    ("lever", "fampay"): "Fam",
    ("lever", "safe"): "Safe Security",
    ("lever", "zimperium"): "Zimperium",
    ("lever", "acceldata"): "Acceldata",
}


def public_boards(settings):
    return (
        ("greenhouse", settings.boards),
        ("lever", settings.lever_boards),
        ("ashby", settings.ashby_boards),
    )


def company_display_name(provider, board, source_name=None):
    reviewed = REVIEWED_COMPANY_NAMES.get((provider, board))
    return reviewed or source_name or "Employer"


def load_approved_boards(path):
    """Read an operator-reviewed source catalog. Pending records never enable a feed."""
    import json
    import re
    from pathlib import Path
    from urllib.parse import urlsplit

    blocked = set()
    enabled = {provider: [] for provider in ("greenhouse", "lever", "ashby")}
    try:
        records = json.loads(Path(path).read_text(encoding="utf-8"))["sources"]
        if not isinstance(records, list):
            raise ValueError
        for record in records:
            if record.get("status") != "approved":
                provider, board = record.get("provider"), record.get("board_id")
                if isinstance(provider, str) and isinstance(board, str):
                    blocked.add((provider, board))
                continue
            provider = record["provider"]
            if provider == "csv":
                continue
            url = urlsplit(record["official_career_url"])
            if (
                provider not in enabled
                or not re.fullmatch(r"[a-zA-Z0-9_-]{1,70}", record["board_id"])
                or not {"collection", "public_display"}.issubset(record["approved_uses"])
                or not record["approved_by"].strip()
                or not record["reviewed_at"].strip()
                or url.scheme != "https" or not url.hostname or url.username is not None
            ):
                raise ValueError
            enabled[provider].append(record["board_id"])
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        raise ValueError("SOURCE_CATALOG must contain valid reviewed employer board records.") from None
    return {
        provider: tuple(board for board in dict.fromkeys(boards) if (provider, board) not in blocked)
        for provider, boards in enabled.items()
    }
