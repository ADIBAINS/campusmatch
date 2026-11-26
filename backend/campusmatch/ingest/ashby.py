"""Published postings from an explicitly allowlisted Ashby board."""

import json
from time import monotonic
from urllib.parse import urlsplit

import httpx2

from campusmatch.ingest.greenhouse import (
    MAX_POSTINGS,
    TOKEN,
    Snapshot,
    SourceReadError,
    normalize_job,
)

BASE = "https://api.ashbyhq.com/posting-api/job-board"
HOST = "jobs.ashbyhq.com"
MAX_BODY_BYTES = 16 * 1024 * 1024


def posting_id(board, url):
    parsed = urlsplit(url)
    parts = parsed.path.strip("/").split("/")
    if (
        parsed.scheme != "https"
        or parsed.netloc != HOST
        or len(parts) != 2
        or parts[0].casefold() != board.casefold()
        or not TOKEN.fullmatch(parts[1])
    ):
        raise ValueError("Invalid Ashby posting URL")
    return parts[1]


def normalize_ashby(board, posting):
    url = posting["jobUrl"]
    external = posting_id(board, url)
    primary = posting.get("location") or ""
    secondary = [item["location"] for item in posting.get("secondaryLocations") or ()]
    workplace = posting.get("workplaceType")
    locations = [name for name in (primary, *secondary) if name]
    match_location = primary
    if workplace != "Remote":
        address = (posting.get("address") or {}).get("postalAddress") or {}
        if (
            primary
            and "," not in primary
            and primary.casefold() != "india"
            and address.get("addressCountry") == "India"
        ):
            match_location = f"{primary}, India"
        match_location = " | ".join(filter(None, (match_location, *secondary)))
    compensation = posting.get("compensation") or {}
    item = normalize_job(
        board,
        {
            "id": external,
            "title": posting["title"],
            "company_name": board,
            "location": {"name": match_location},
            "content": posting.get("descriptionHtml"),
            "plain_content": posting.get("descriptionPlain"),
            "absolute_url": f"https://{HOST}/{board}/{external}",
            "source_fields": posting,
            "board_fields": {
                key: value
                for key, value in {
                    "location": primary or None,
                    "all_locations": locations or None,
                    "workplace_type": workplace,
                    "commitment": posting.get("employmentType"),
                    "published_at": posting.get("publishedAt"),
                    "team": posting.get("team"),
                    "department": posting.get("department"),
                    "salary_range": compensation.get(
                        "scrapeableCompensationSalarySummary"
                    )
                    or compensation.get("compensationTierSummary"),
                }.items()
                if value is not None
            },
        },
        provider="ashby",
    )
    if posting.get("employmentType") == "Intern":
        item.update(job_type="internship", seniority="intern")
    item["id"] = f"ashby:{board}:{external}"
    item["source_reference"] = {
        "url": item["url"],
        "board": board,
        "id": external,
        "endpoint": f"{BASE}/{board}",
    }
    return item


class Ashby:
    def __init__(self, settings, client):
        self.settings = settings
        self.client = client

    def fetch(self, board):
        if board not in self.settings.ashby_boards or not TOKEN.fullmatch(board):
            raise SourceReadError("Board is outside ASHBY_BOARDS")
        try:
            payload = bytearray()
            deadline = monotonic() + self.settings.source_timeout
            with self.client.stream(
                "GET",
                f"{BASE}/{board}",
                params={"includeCompensation": "true"},
                timeout=self.settings.source_timeout,
            ) as response:
                response.raise_for_status()
                for chunk in response.iter_bytes(chunk_size=65_536):
                    if monotonic() >= deadline:
                        raise SourceReadError("Ashby snapshot timed out")
                    if len(payload) + len(chunk) > MAX_BODY_BYTES:
                        raise SourceReadError(
                            "Ashby snapshot exceeded the response limit"
                        )
                    payload.extend(chunk)
            body = json.loads(payload)
            jobs = body["jobs"]
            if (
                body.get("apiVersion") != "1"
                or not isinstance(jobs, list)
                or len(jobs) > MAX_POSTINGS
            ):
                raise ValueError("Invalid Ashby snapshot")
            postings = {}
            for job in jobs:
                listed = job["isListed"]
                if not isinstance(listed, bool):
                    raise ValueError("Invalid listing visibility")
                if not listed:
                    continue
                item = normalize_ashby(board, job)
                if item["external_id"] in postings:
                    raise ValueError("Duplicate Ashby posting")
                postings[item["external_id"]] = item
        except (
            httpx2.HTTPError,
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
        ) as error:
            raise SourceReadError(
                f"Ashby read failed ({type(error).__name__})"
            ) from error
        return Snapshot(board, list(postings.values()))
