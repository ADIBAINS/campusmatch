"""Published postings from the allowlisted Lever global API."""

from time import monotonic

import httpx2

from campusmatch.ingest.greenhouse import (
    INTERN, MAX_PAGES, TOKEN, Snapshot, SourceReadError, normalize_job,
)

BASE = "https://api.lever.co/v0/postings"
PAGE_SIZE = 100


def normalize_lever(board, posting):
    external = posting["id"]
    categories = posting.get("categories") or {}
    location = categories.get("location") or ""
    all_locations = categories.get("allLocations") or posting.get("allLocations") or []
    sections = [
        posting.get("description"), posting.get("salaryDescription"),
        *(
            (item.get("text") or "") + "\n" + (item.get("content") or "")
            for item in posting.get("lists") or ()
        ),
        posting.get("additional"),
    ]
    item = normalize_job(board, {
        "id": external,
        "title": posting["text"],
        "company_name": posting.get("companyName"),
        "location": {"name": location},
        "additional_locations": all_locations,
        "content": "\n".join(filter(None, sections)),
        "absolute_url": posting["hostedUrl"],
        "source_fields": posting,
        "board_fields": {
            key: value
            for key, value in {
                "workplace_type": posting.get("workplaceType"),
                "location": location or None,
                "country": posting.get("country"),
                "all_locations": all_locations or None,
                "commitment": categories.get("commitment"),
                "team": categories.get("team"),
                "department": categories.get("department"),
                "salary_range": posting.get("salaryRange"),
                "created_at": posting.get("createdAt"),
            }.items()
            if value is not None
        },
    }, provider="lever")
    if INTERN.search(categories.get("commitment") or ""):
        item.update(job_type="internship", seniority="intern")
    item["id"] = f"lever:{board}:{external}"
    item["source_reference"] = {
        "url": item["url"], "board": board, "id": external,
        "endpoint": f"{BASE}/{board}/{external}",
    }
    return item


class Lever:
    def __init__(self, settings, client):
        self.settings = settings
        self.client = client

    def fetch(self, board):
        if board not in self.settings.lever_boards or not TOKEN.fullmatch(board):
            raise SourceReadError("Board is outside LEVER_BOARDS")
        deadline = monotonic() + self.settings.source_timeout
        postings = {}
        try:
            for page_number in range(MAX_PAGES):
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise SourceReadError("Lever snapshot timed out")
                response = self.client.get(
                    f"{BASE}/{board}",
                    params={"mode": "json", "skip": page_number * PAGE_SIZE, "limit": PAGE_SIZE},
                    timeout=httpx2.Timeout(remaining),
                )
                response.raise_for_status()
                page = response.json()
                if not isinstance(page, list) or len(page) > PAGE_SIZE:
                    raise ValueError("Expected a list of at most one page of postings")
                for item in page:
                    external = item["id"]
                    if not isinstance(external, str) or not TOKEN.fullmatch(external):
                        raise ValueError("Invalid source posting ID")
                    if external in postings:
                        raise ValueError("Duplicate posting across API pages")
                    postings[external] = normalize_lever(board, item)
                if len(page) < PAGE_SIZE:
                    return Snapshot(board, list(postings.values()))
        except (httpx2.HTTPError, KeyError, TypeError, ValueError, AttributeError) as error:
            raise SourceReadError(f"Lever read failed ({type(error).__name__})") from error
        raise SourceReadError("Lever exceeded the page limit")
