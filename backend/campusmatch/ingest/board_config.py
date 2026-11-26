import csv
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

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

BOARD_SETTINGS = {
    "greenhouse": "boards", "lever": "lever_boards", "lever_eu": "lever_eu_boards",
    "ashby": "ashby_boards",
}
BOARD_ID = re.compile(r"[a-zA-Z0-9_-]{1,70}")
BOARD_HOSTS = {
    "boards.greenhouse.io": "greenhouse", "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever", "jobs.eu.lever.co": "lever_eu", "jobs.ashbyhq.com": "ashby",
}
PROVIDER_DOCS = {
    "greenhouse": "https://docs.greenhouse.io/job-board.html#list-jobs",
    "lever": "https://github.com/lever/postings-api#introduction",
    "lever_eu": "https://github.com/lever/postings-api#introduction",
    "ashby": "https://developers.ashbyhq.com/docs/public-job-posting-api",
}


def public_boards(settings):
    return tuple((provider, getattr(settings, attr)) for provider, attr in BOARD_SETTINGS.items())


def company_display_name(provider, board, source_name=None):
    reviewed = REVIEWED_COMPANY_NAMES.get((provider, board))
    return reviewed or source_name or "Employer"


def discover_sources(path, catalog):
    """Convert reviewed links from a directory or employer list into pending records."""
    records = json.loads(Path(catalog).read_text(encoding="utf-8"))["sources"]
    known = {(record["provider"], record["board_id"].casefold()) for record in records}
    candidates = []
    rejected_rows = []
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        if not {"employer_name", "board_url"}.issubset(rows.fieldnames or ()):
            raise ValueError("CSV needs employer_name and board_url columns.")
        for number, row in enumerate(rows, start=2):
            name = (row["employer_name"] or "").strip()
            try:
                url = urlsplit((row["board_url"] or "").strip())
                parts = url.path.strip("/").split("/")
                provider = BOARD_HOSTS.get(url.netloc.lower())
                board = parts[0]
                if not name or url.scheme != "https" or not provider or not BOARD_ID.fullmatch(board):
                    raise ValueError
                if len(parts) > 1:
                    suffix = parts[1:]
                    if provider == "greenhouse":
                        valid = len(suffix) == 2 and suffix[0] == "jobs" and suffix[1].isascii() and suffix[1].isdigit()
                    else:
                        valid = len(suffix) == 1 and BOARD_ID.fullmatch(suffix[0])
                    if not valid:
                        raise ValueError
            except ValueError:
                rejected_rows.append(number)
                continue
            key = (provider, board.casefold())
            if key in known:
                continue
            known.add(key)
            candidates.append({
                "employer_id": board.casefold(),
                "employer_name": name,
                "provider": provider,
                "board_id": board,
                "official_career_url": f"https://{url.netloc.lower()}/{board}",
                "india_relevance": "",
                "terms_url": PROVIDER_DOCS[provider],
                "reviewer": "",
                "reviewed_at": "",
                "approved_uses": [],
                "takedown_contact": "",
                "status": "pending",
            })
    return {"sources": candidates, "rejected_rows": rejected_rows}


def load_approved_boards(path):
    """Read an operator-reviewed source catalog. Pending records never enable a feed."""
    blocked = set()
    enabled = {provider: [] for provider in BOARD_SETTINGS}
    try:
        records = json.loads(Path(path).read_text(encoding="utf-8"))["sources"]
        if not isinstance(records, list):
            raise ValueError
        for record in records:
            if record.get("status") != "approved":
                provider, board = record.get("provider"), record.get("board_id")
                if isinstance(provider, str) and isinstance(board, str):
                    blocked.add((provider, board.casefold()))
                continue
            provider = record["provider"]
            if provider == "csv":
                continue
            url = urlsplit(record["official_career_url"])
            if (
                provider not in enabled
                or not BOARD_ID.fullmatch(record["board_id"])
                or not {"collection", "public_display"}.issubset(record["approved_uses"])
                or not record["approved_by"].strip()
                or not record["reviewed_at"].strip()
                or url.scheme != "https" or not url.hostname or url.username is not None
            ):
                raise ValueError
            if all(board.casefold() != record["board_id"].casefold() for board in enabled[provider]):
                enabled[provider].append(record["board_id"])
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        raise ValueError("SOURCE_CATALOG must contain valid reviewed employer board records.") from None
    return {
        provider: tuple(board for board in boards if (provider, board.casefold()) not in blocked)
        for provider, boards in enabled.items()
    }
