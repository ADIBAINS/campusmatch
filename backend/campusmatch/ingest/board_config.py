import csv
from functools import lru_cache
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

BUNDLED_CATALOG = Path(__file__).with_name("employer-boards.json")


BOARD_SETTINGS = {
    "greenhouse": "boards", "lever": "lever_boards", "lever_eu": "lever_eu_boards",
    "ashby": "ashby_boards",
}
BOARD_ID = re.compile(r"[a-zA-Z0-9_-]{1,70}")
BOARD_HOSTS = {
    "boards.greenhouse.io": "greenhouse", "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever", "jobs.eu.lever.co": "lever_eu", "jobs.ashbyhq.com": "ashby",
}
def public_boards(settings):
    return tuple((provider, getattr(settings, attr)) for provider, attr in BOARD_SETTINGS.items())


@lru_cache(maxsize=1)
def bundled_names():
    return {
        (record["provider"], record["board_id"].casefold()): record["employer_name"]
        for record in read_catalog(BUNDLED_CATALOG)
    }


def company_display_name(provider, board, source_name=None):
    return bundled_names().get((provider, board.casefold())) or source_name or "Employer"


def read_catalog(path):
    records = json.loads(Path(path).read_text(encoding="utf-8"))["sources"]
    if not isinstance(records, list):
        raise ValueError("Expected a list of source records.")
    return records


def discover_sources(path, catalog, *, apply=False):
    """Convert public hosted board links into crawlable source records."""
    records = read_catalog(catalog)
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
                "employer_name": name,
                "provider": provider,
                "board_id": board,
                "official_career_url": f"https://{url.netloc.lower()}/{board}",
            })
    if apply and candidates:
        target = Path(catalog)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as output:
            temp = Path(output.name)
            try:
                json.dump({"sources": records + candidates}, output, indent=2, ensure_ascii=False)
                output.write("\n")
                output.close()
                temp.chmod(target.stat().st_mode & 0o777)
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
    return {"sources": candidates, "rejected_rows": rejected_rows}


def load_boards(path, manual=None):
    """Enable valid catalog boards, with explicit disables overriding every input."""
    manual = manual or {}
    enabled = {provider: {} for provider in BOARD_SETTINGS}
    blocked = set()
    try:
        for record in read_catalog(path):
            provider = record["provider"]
            if provider == "csv":
                continue
            board = record["board_id"]
            if provider not in enabled or not BOARD_ID.fullmatch(board):
                raise ValueError
            key = board.casefold()
            if record.get("status") == "disabled" or record.get("enabled") is False:
                blocked.add((provider, key))
            else:
                enabled[provider].setdefault(key, board)
        for provider, boards in manual.items():
            for board in boards:
                if not BOARD_ID.fullmatch(board):
                    raise ValueError
                enabled[provider].setdefault(board.casefold(), board)
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        raise ValueError("SOURCE_CATALOG must contain valid employer board records.") from None
    return {
        provider: tuple(board for key, board in boards.items() if (provider, key) not in blocked)
        for provider, boards in enabled.items()
    }
