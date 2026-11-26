from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from html import unescape
from html.parser import HTMLParser
import logging
import os
import re
from time import monotonic
from threading import Lock
from urllib.parse import urljoin, urlsplit
from uuid import uuid4

import httpx2
from sqlalchemy import and_, insert, select, text, update

from campusmatch.db.core import epoch
from campusmatch.db.schema import jobs, revisions, sources, sync_runs
from campusmatch.ingest.board_config import company_display_name
from campusmatch.ingest.store import upsert_snapshot
from campusmatch.ingest.version import NORMALIZER_VERSION
from campusmatch.search.contracts import CITY_ALIASES, INDIA_CITIES, role_family, skill_id
from campusmatch.search.repository import safe_url

BASE = "https://boards-api.greenhouse.io/v1/boards"
TOKEN = re.compile(r"[a-zA-Z0-9_-]{1,70}")
MAX_PAGES = 100
MAX_POSTINGS = 50_000
FAILED_SYNC_RETRY_SECONDS = 1800
logger = logging.getLogger("campusmatch.ingest")
fallback_lock = Lock()


class SourceReadError(Exception):
    pass


class SyncBusy(Exception):
    pass


def source_network_enabled():
    return (
        os.getenv("CAMPUSMATCH_PUBLIC_SOURCE_NETWORK") == "1"
        and os.getenv("CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD") == "0"
    )


class PlainText(HTMLParser):
    block = {
        "p",
        "div",
        "li",
        "br",
        "tr",
        "h1",
        "h2",
        "h3",
        "h4",
        "ul",
        "ol",
        "section",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.suppressed = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.suppressed += 1
        elif tag in self.block:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.suppressed:
            self.suppressed -= 1
        elif tag in self.block:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.suppressed:
            self.parts.append(data)


def normalize_html(value):
    parser = PlainText()
    parser.feed(unescape(value))
    parser.close()
    return "\n".join(
        line
        for line in (
            " ".join(part.split()) for part in "".join(parser.parts).splitlines()
        )
        if line
    )


def parse_source_time(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, (int, float)):
            seconds = value / 1000 if abs(value) >= 1_000_000_000_000 else value
            return int(datetime.fromtimestamp(seconds, UTC).timestamp())
        if isinstance(value, str):
            candidate = value.strip()
            if not candidate:
                return None
            if re.fullmatch(r"-?\d+(?:\.\d+)?", candidate):
                number = float(candidate)
                seconds = number / 1000 if abs(number) >= 1_000_000_000_000 else number
                return int(datetime.fromtimestamp(seconds, UTC).timestamp())
            parsed = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
            # Do not invent a timezone for a source date that omits its offset.
            if parsed.tzinfo is None:
                return None
            return int(parsed.astimezone(UTC).timestamp())
    except (OverflowError, OSError, ValueError):
        return None
    return None


@dataclass(frozen=True)
class Snapshot:
    board: str
    jobs: list[dict]


class Greenhouse:
    def __init__(self, settings, client=None):
        self.settings = settings
        self.client = client or httpx2.Client(trust_env=False, follow_redirects=False)

    def fetch(self, board):
        if board not in self.settings.boards or not TOKEN.fullmatch(board):
            raise SourceReadError("Board is outside GREENHOUSE_BOARDS")
        endpoint = f"{BASE}/{board}/jobs"
        url = f"{endpoint}?content=true"
        seen_urls, items = set(), {}
        deadline = monotonic() + self.settings.source_timeout
        expected = None
        try:
            while url:
                parsed, original = urlsplit(url), urlsplit(endpoint)
                if (
                    (parsed.scheme, parsed.netloc, parsed.path)
                    != (original.scheme, original.netloc, original.path)
                    or url in seen_urls
                    or len(seen_urls) >= MAX_PAGES
                ):
                    raise SourceReadError(
                        "Source pagination outside the board endpoint or cyclic"
                    )
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise SourceReadError("Greenhouse snapshot timed out")
                seen_urls.add(url)
                response = self.client.get(url, timeout=httpx2.Timeout(remaining))
                response.raise_for_status()
                body = response.json()
                page = body["jobs"]
                if not isinstance(page, list):
                    raise ValueError("jobs must be a list")
                total = body.get("meta", {}).get("total")
                if isinstance(total, int) and not isinstance(total, bool):
                    if not 0 <= total <= MAX_POSTINGS or (
                        expected is not None and total != expected
                    ):
                        raise SourceReadError("Source total changed during pagination")
                    expected = total
                for job in page:
                    external = job["id"]
                    if (
                        not isinstance(external, int)
                        or isinstance(external, bool)
                        or external < 0
                        or external in items
                        or len(items) >= MAX_POSTINGS
                    ):
                        raise SourceReadError("Duplicate or invalid source identity")
                    items[external] = job
                more = response.links.get("next", {}).get("url") or body.get(
                    "meta", {}
                ).get("next")
                url = urljoin(url, more) if more else None
            if expected is not None and len(items) != expected:
                raise SourceReadError("Partial source snapshot")
            return Snapshot(
                board, [normalize_job(board, job) for job in items.values()]
            )
        except (
            httpx2.HTTPError,
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
            OSError,
        ) as error:
            raise SourceReadError(
                f"Greenhouse read failed ({type(error).__name__})"
            ) from error


FLAGS = re.I
INTERN = re.compile(r"\b(intern|internship|co-op)\b", FLAGS)
PAID = re.compile(
    r"\b(?:paid internship|this internship is paid|paid intern position)\b", FLAGS
)
UNPAID = re.compile(r"\b(?:unpaid internship|this internship is unpaid)\b", FLAGS)
AMOUNT = re.compile(
    r"(?P<currency>INR|₹|USD|EUR|GBP)\s*(?P<min>\d[\d,]*(?:\.\d+)?)(?P<min_k>\s*k\b)?"
    r"(?:\s*(?:–|—|-|to)\s*(?:INR|₹|USD|EUR|GBP)?\s*(?P<max>\d[\d,]*(?:\.\d+)?)(?P<max_k>\s*k\b)?)?"
    r"\s*(?:per\s+|/\s*|a\s+)(?P<period>month|year|week|hour)\b",
    FLAGS,
)
YEAR_PATTERN = r"(?:20\d{2})(?:\s*(?:,|and|or|&)\s*(?:20\d{2}))*"
YEARS = re.compile(
    rf"\b(?:students|applicants|candidates) graduating in (?P<years>{YEAR_PATTERN})\s+(?:can apply|are eligible|may apply)\b"
    rf"|\bwe accept (?:students|applicants|candidates) graduating in {YEAR_PATTERN}\b"
    rf"|\b(?:open to|only) (?:the )?(?:class|batch) of (?P<batch>{YEAR_PATTERN})\b"
    rf"|\bfinal[ -]year\s*\(graduating (?P<final>{YEAR_PATTERN})\)",
    FLAGS,
)
DENIED = re.compile(
    rf"\b(?:students|applicants|candidates) graduating in (?P<years>{YEAR_PATTERN})\s+(?:are not eligible|cannot apply)\b",
    FLAGS,
)
TECH = re.compile(
    r"(?<![\w.+#])(?:golang|go(?=\b(?: language| services| programming| code| and|,|\/))|postgresql|postgres|sql|python|typescript|javascript|java|react|rust|c\+\+|c#|\.net|node\.js)(?![\w.+#])",
    FLAGS,
)
REMOTE = {
    "IN": re.compile(
        r"\b(?:remote\s*[:,·–—(/-]?\s*(?:(?:within|from|in)\s+)?India\b|India\s*[-,/·(]\s*remote\b|work remotely (?:within|from anywhere in) India\b)",
        FLAGS,
    ),
    "US": re.compile(
        r"\b(?:remote\s*[:,·–—(/-]?\s*(?:(?:within|from|in)\s+)?(?:US|USA|United States)\b|(?:US|USA|United States)\s*[-,/·(]\s*remote\b)",
        FLAGS,
    ),
    "WORLD": re.compile(
        r"\b(?:remote\s*[:·–—(/-]?\s*(?:worldwide|globally)\b|worldwide remote\b|work remotely from anywhere in the world\b)",
        FLAGS,
    ),
}
OFFICE = re.compile(
    r"\b(?:at|from|in|based (?:at|in)) (?:our |the )?(?P<city>New Delhi|Delhi|Gurgaon|Gurugram|Noida|Greater Noida|Ghaziabad|Faridabad|Bengaluru|Bangalore|Hyderabad|Pune|Mumbai)(?:, India)? office\b",
    FLAGS,
)
ADVANCED = re.compile(r"\b(?:senior|staff|principal|manager|head|architect|advanced|lead)\b", FLAGS)
GRADUATE = re.compile(r"\b(?:new grad(?:uate)?s?|recent graduates?|graduate (?:engineer|trainee)|freshers?)\b", FLAGS)
EARLY_CAREER = re.compile(r"\b(?:junior|entry[ -]level|early[ -]career|associate)\b", FLAGS)
EXPERIENCE = re.compile(
    r"(?<![\d.])(?P<minimum>\d{1,2})(?:\s*(?:-|–|—|to)\s*\d{1,2})?\s*(?:\+|or more)?\s*years?"
    r"\s+(?:of\s+)?(?:[\w-]+\s+){0,7}experience\b", FLAGS,
)
COMPUTING = re.compile(
    r"\b(?:software|sde|(?:back|front|full)[ -]?end|data (?:scientist|science|engineer|analyst)"
    r"|machine learning|gen(?:erative)? ai|ai engineer|android|ios|devops|cloud engineer"
    r"|platform engineer|security engineer|cybersecurity|quality assurance engineer"
    r"|qa automation|site reliability|web developer|computer science"
    r"|quality assurance engineering(?=\s*\(QAE\))"
    r"|(?:IC|ASIC|FPGA|RTL|VLSI) (?:design|verification|validation)"
    r"(?=\s+(?:engineer(?:ing)?|intern(?:ship)?)\b))\b", FLAGS,
)
MOVE = re.compile(
    r"\b(?:(?:we (?:offer|provide)|we can provide)\s+(?:visa sponsorship|relocation (?:assistance|support))"
    r"|(?:visa sponsorship|relocation (?:assistance|support|package))\s+(?:is\s+)?(?:available|provided|offered)"
    r"|(?:eligible|qualify) for (?:visa sponsorship|relocation (?:assistance|support)))\b", FLAGS,
)
NO_MOVE = re.compile(
    r"\b(?:no (?:visa sponsorship|relocation)|(?:sponsorship|relocation (?:assistance|support))"
    r"\s+(?:is\s+)?(?:unavailable|not\b)|(?:cannot|unable to|do not|don't|will not)\s+(?:sponsor|provide relocation)"
    r"|without (?:visa sponsorship|relocation))\b", FLAGS,
)
OFFSHORE_OFFICES = {
    city.casefold(): city for city in ("Tokyo", "Osaka", "Kyoto", "Fukuoka", "London", "Berlin", "Singapore", "Dubai")
}
REMOTE_LOCATION = re.compile(r"^remote(?:\s*[:,·–—(/-]\s*.+)?$", FLAGS)
REMOTE_COUNTRIES = {
    "india": "IN", "us": "US", "usa": "US", "united states": "US", "worldwide": "WORLD",
    "canada": "CA", "uk": "GB", "united kingdom": "GB", "australia": "AU", "new zealand": "NZ",
    "germany": "DE", "france": "FR", "spain": "ES", "portugal": "PT", "italy": "IT",
    "poland": "PL", "netherlands": "NL", "ireland": "IE", "sweden": "SE", "denmark": "DK",
    "brazil": "BR", "mexico": "MX", "argentina": "AR", "colombia": "CO", "chile": "CL",
    "singapore": "SG", "japan": "JP", "philippines": "PH", "indonesia": "ID", "israel": "IL",
    "south africa": "ZA", "kenya": "KE", "nigeria": "NG", "united arab emirates": "AE",
}
INDIA_OFFICES = {
    **CITY_ALIASES, **{city.casefold(): city for city in (*INDIA_CITIES, "India")},
    "gurgaon district": "Gurugram",
}


def normalize_job(board, item, provider="greenhouse"):
    identifier = str(item["id"])
    title = " ".join(item["title"].split())
    raw_location = " ".join((item.get("location") or {}).get("name", "").split())
    content = item.get("content")
    body = normalize_html(content) if content else "\n".join(
        line for part in (item.get("plain_content") or "").splitlines()
        if (line := " ".join(part.split()))
    )
    # Keep searchable text employer-authored; board fields and classifications stay separate.
    canonical = body
    link = safe_url(item["absolute_url"])
    if not title or not link:
        raise ValueError("Posting lacks a safe canonical URL or title")
    company = company_display_name(provider, board, item.get("company_name") or board)
    quotes = {}
    places = []
    board_fields = item.get("board_fields") or {
        key: value
        for key, value in {
            "location": raw_location or None,
            "company_name": item.get("company_name"),
            "created_at": item.get("created_at"),
            "team": item.get("departments"),
        }.items()
        if value is not None
    }
    source_fields = item.get("source_fields", item)
    alternate_locations = item.get("additional_locations") or []
    if not isinstance(alternate_locations, list) or any(not isinstance(place, str) for place in alternate_locations):
        raise ValueError("Invalid additional posting locations")
    listed_locations = [
        location.strip() for field in (raw_location, *alternate_locations)
        for chunk in field.split(";")
        for location in (
            [chunk] if re.search(r"\bremote\b", chunk, FLAGS)
            else re.split(r"\s*(?:/|\|)\s*", chunk)
        )
        if location.strip()
    ]
    workplace_type = str(board_fields.get("workplace_type") or "").casefold()
    if provider == "greenhouse" and not workplace_type and listed_locations and all(
        REMOTE_LOCATION.fullmatch(place) and not re.search(r"\b(?:hybrid|on[- ]?site)\b", place, FLAGS)
        for place in listed_locations
    ):
        workplace_type = "remote"
    board_remote = set()
    generic_remote = {"remote", "work from home", "wfh"}
    for location in listed_locations:
        for country, regex in REMOTE.items():
            if regex.search(location):
                board_remote.add(country)
        if workplace_type == "remote":
            region = re.sub(r"^remote\s*[:,·–—(/-]\s*", "", location, flags=FLAGS).rstrip(")").strip()
            if country := REMOTE_COUNTRIES.get(region.casefold()):
                board_remote.add(country)
        elif location.casefold() not in generic_remote and "remote" not in location.casefold():
            office = re.sub(r"^India\s*[-–—:]\s*", "", location, flags=FLAGS)
            primary = office.split(",")[0].strip().casefold()
            if primary in INDIA_OFFICES or re.search(r",\s*India$", location, FLAGS):
                city = INDIA_OFFICES.get(primary, location.split(",")[0].strip())
                places.append(("office", city))
                if primary not in INDIA_OFFICES:
                    places.append(("office", "India"))
            elif primary in OFFSHORE_OFFICES:
                places.append(("office", OFFSHORE_OFFICES[primary]))
            elif workplace_type in {"onsite", "on-site", "hybrid"}:
                places.append(("office", location.split(",")[0].strip()))

    if (
        board_fields.get("country") == "IN"
        and workplace_type != "remote"
        and not any(
            location.casefold() in generic_remote or "remote" in location.casefold()
            for location in listed_locations
        )
        and (listed_locations or workplace_type in {"on-site", "onsite", "hybrid"})
    ):
        places.append(("office", "India"))

    for match in OFFICE.finditer(body):
        places.append(("office", CITY_ALIASES[match["city"].casefold()]))
        quotes.setdefault("location", []).append(match[0])
    if any(mode == "office" and place in INDIA_CITIES for mode, place in places):
        places = [place for place in places if place != ("office", "India")]

    # A named board region outranks prose. A generic remote label leaves the region unknown
    # unless the employer explicitly names it in the description.
    named_board_region = bool(board_remote) or any(
        (
            workplace_type == "remote" and location.casefold() not in generic_remote
        ) or re.search(r"\bremote\s*[:·–—(/-]\s*\w", location, FLAGS)
        for location in listed_locations
    )
    body_remote = set()
    for country, regex in REMOTE.items():
        text_match = regex.search(body)
        if text_match and (not named_board_region or country in board_remote):
            body_remote.add(country)
            quotes.setdefault("location", []).append(text_match[0])
    places.extend(("remote", country) for country in (board_remote | body_remote))
    technical_status = "technical" if COMPUTING.search(title) else "uncertain"
    relocation = MOVE.search(body)
    if relocation and not NO_MOVE.search(body) and any(
        mode == "office" and place in OFFSHORE_OFFICES.values() for mode, place in places
    ):
        quotes["relocation"] = relocation[0]

    experiences = list(EXPERIENCE.finditer(body))
    if experiences:
        quotes["experience"] = [match[0] for match in experiences]
    if INTERN.search(title):
        seniority = "intern"
    elif ADVANCED.search(title) or any(int(match["minimum"]) > 3 for match in experiences):
        seniority = "advanced"
    elif GRADUATE.search(title):
        seniority = "graduate"
    elif EARLY_CAREER.search(title) or experiences:
        seniority = "junior"
    else:
        seniority = "unknown"

    amount = AMOUNT.search(body)
    paid, unpaid = PAID.search(body), UNPAID.search(body)
    pay_status, compensation = "unknown", {}
    if unpaid and not (paid or amount):
        pay_status, quotes["pay"] = "unpaid", unpaid[0]
    elif (
        (paid or amount)
        and not unpaid
        and not re.search(r"\bnot (?:a )?paid internship\b", body, FLAGS)
    ):
        pay_status, quotes["pay"] = "paid", (amount or paid)[0]
        if amount:
            minimum = float(amount["min"].replace(",", "")) * (
                1000 if amount["min_k"] else 1
            )
            maximum = float((amount["max"] or amount["min"]).replace(",", "")) * (
                1000
                if amount["max_k"] or (not amount["max"] and amount["min_k"])
                else 1
            )
            if 0 < minimum <= maximum <= 100_000_000:
                compensation = {
                    "pay_min": int(minimum),
                    "pay_max": int(maximum),
                    "period": amount["period"].lower(),
                    "currency": "INR"
                    if amount["currency"] == "₹"
                    else amount["currency"].upper(),
                }

    accepts = list(YEARS.finditer(body))
    rejects = list(DENIED.finditer(body))

    def mentioned(matches):
        return {
            int(year)
            for match in matches
            for year in re.findall(r"\b20\d{2}\b", match[0])
        }

    accepted, denied = mentioned(accepts), mentioned(rejects)
    if accepted & denied:
        accepts, rejects, accepted, denied = [], [], set(), set()
    if accepts or rejects:
        quotes["eligibility"] = [match[0] for match in accepts + rejects]
    tech = list(TECH.finditer(body))
    if tech:
        quotes["skills"] = list(dict.fromkeys(match[0] for match in tech))[:20]
    return {
        "id": f"gh:{board}:{identifier}",
        "external_id": identifier,
        "title": title,
        "company": company,
        "url": link,
        "text": canonical,
        "role": role_family(title) or "other",
        "job_type": "internship" if INTERN.search(title) else "other",
        "closed": item.get("closed") is True or item.get("status") == "closed",
        "seniority": seniority,
        "source_fields": source_fields,
        "board_fields": board_fields,
        "technical_status": technical_status,
        "source_created_at": parse_source_time(
            source_fields.get("createdAt", source_fields.get("created_at"))
            if isinstance(source_fields, dict)
            else None
        ),
        "locations": sorted(set(places)),
        "pay_status": pay_status,
        **compensation,
        "years": sorted(accepted),
        "denied_years": sorted(denied),
        "skills": sorted({skill_id(match[0]) for match in tech}),
        "evidence": quotes,
        "source_reference": {
            "url": link,
            "board": board,
            "id": identifier,
            "updated_at": item.get("updated_at"),
            "endpoint": f"{BASE}/{board}/jobs/{identifier}",
        },
    }


@contextmanager
def board_lock(engine, board, provider_name="greenhouse"):
    if engine.dialect.name != "postgresql":
        if not fallback_lock.acquire(blocking=False):
            raise SyncBusy("Fixture sync test already running")
        try:
            yield
        finally:
            fallback_lock.release()
        return
    query = "SELECT pg_try_advisory_lock(hashtextextended(:board, 0))"
    with engine.connect() as connection:
        key = {"board": f"campusmatch:{provider_name}:{board}"}
        acquired = connection.scalar(text(query), key)
        connection.commit()
        if not acquired:
            raise SyncBusy(f"Sync already running for {board}")
        try:
            yield
        finally:
            connection.execute(
                text("SELECT pg_advisory_unlock(hashtextextended(:board, 0))"), key
            )
            connection.commit()


def run_sync(
    engine, settings, board, *, provider=None, client=None, now=None, scheduled=False,
    provider_name="greenhouse",
):
    from campusmatch.ingest.ashby import Ashby
    from campusmatch.ingest.lever import Lever, LeverEU

    adapter, prefix, allowed, env_name = {
        "greenhouse": (Greenhouse, "gh", settings.boards, "GREENHOUSE_BOARDS"),
        "lever": (Lever, "lever", settings.lever_boards, "LEVER_BOARDS"),
        "lever_eu": (LeverEU, "lever_eu", settings.lever_eu_boards, "LEVER_EU_BOARDS"),
        "ashby": (Ashby, "ashby", settings.ashby_boards, "ASHBY_BOARDS"),
    }[provider_name]
    if board not in allowed or not TOKEN.fullmatch(board):
        raise SourceReadError(f"Board is outside {env_name}")
    if provider is None and settings.data_mode != "live":
        raise SourceReadError("Public sync requires DATA_MODE=live.")
    if provider is None and not source_network_enabled():
        raise SourceReadError(
            "Set CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1 and CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0."
        )
    start = epoch() if now is None else now
    source = f"{prefix}:{board}"
    run = uuid4().hex
    with board_lock(engine, board, provider_name):
        with engine.begin() as connection:
            current = (
                connection.execute(select(sources).where(sources.c.id == source))
                .mappings()
                .one_or_none()
            )
            if current and not current["enabled"]:
                raise SourceReadError("Source is disabled")
            outdated_revision = connection.scalar(
                select(revisions.c.job_id)
                .select_from(
                    jobs.join(
                        revisions,
                        and_(
                            revisions.c.job_id == jobs.c.id,
                            revisions.c.revision == jobs.c.current_revision,
                        ),
                    )
                )
                .where(
                    jobs.c.source_id == source,
                    jobs.c.active.is_(True),
                    revisions.c.normalizer_version != NORMALIZER_VERSION,
                )
                .limit(1)
            )
            if (
                scheduled
                and current
                and current["last_complete_at"] is not None
                and start < current["last_complete_at"] + settings.source_refresh_hours * 3600
                and outdated_revision is None
            ):
                return None
            if scheduled and current:
                previous = connection.execute(
                    select(sync_runs.c.outcome, sync_runs.c.finished_at)
                    .where(sync_runs.c.source_id == source)
                    .order_by(sync_runs.c.started_at.desc(), sync_runs.c.finished_at.desc())
                    .limit(1)
                ).one_or_none()
                if (
                    previous and previous.outcome == "failed"
                    and previous.finished_at is not None
                    and start < previous.finished_at + FAILED_SYNC_RETRY_SECONDS
                ):
                    return None
            if not current:
                connection.execute(
                    insert(sources).values(
                        id=source,
                        provider=provider_name,
                        board=board,
                        mode="live",
                        created_at=start,
                    )
                )
            connection.execute(
                update(sync_runs)
                .where(
                    sync_runs.c.source_id == source, sync_runs.c.outcome == "running"
                )
                .values(outcome="abandoned", finished_at=start, error="interrupted")
            )
            connection.execute(
                insert(sync_runs).values(
                    id=run, source_id=source, started_at=start, outcome="running"
                )
            )
        try:
            if provider is None:
                if client is None:
                    with httpx2.Client(trust_env=False, follow_redirects=False) as http:
                        snapshot = adapter(settings, http).fetch(board)
                else:
                    snapshot = adapter(settings, client).fetch(board)
            else:
                snapshot = provider.fetch(board)
            if snapshot.board != board:
                raise SourceReadError("Snapshot source identity differs")
            finished = epoch() if now is None else now
            with engine.begin() as connection:
                upsert_snapshot(connection, source, snapshot.jobs, finished)
                seen = [posting["id"] for posting in snapshot.jobs]
                connection.execute(
                    update(jobs)
                    .where(
                        jobs.c.source_id == source,
                        jobs.c.active.is_(True),
                        jobs.c.id.not_in(seen),
                    )
                    .values(misses=jobs.c.misses + 1, active=jobs.c.misses < 1)
                )
                connection.execute(
                    update(sources)
                    .where(sources.c.id == source)
                    .values(last_complete_at=finished)
                )
                connection.execute(
                    update(sync_runs)
                    .where(sync_runs.c.id == run)
                    .values(
                        complete=True,
                        outcome="success",
                        count=len(seen),
                        finished_at=finished,
                    )
                )
        except Exception as error:
            with engine.begin() as connection:
                connection.execute(
                    update(sync_runs)
                    .where(sync_runs.c.id == run)
                    .values(
                        outcome="failed",
                        finished_at=epoch() if now is None else now,
                        error=type(error).__name__,
                    )
                )
            logger.warning(
                "sync_failed",
                extra={
                    "trace_id": run,
                    "source_id": source,
                    "error_type": type(error).__name__,
                },
            )
            raise
        interns = [
            posting
            for posting in snapshot.jobs
            if posting["job_type"] == "internship" and not posting["closed"]
        ]
        report = {
            "mode": "live-provider",
            "provider": provider_name,
            "board": board,
            "run": run,
            "postings": len(seen),
            "open_internships": len(interns),
            "known_pay": sum(p["pay_status"] != "unknown" for p in interns),
            "known_amount": sum("pay_min" in p for p in interns),
            "known_graduation": sum(
                bool(p["years"] or p["denied_years"]) for p in interns
            ),
            "known_location": sum(bool(p["locations"]) for p in interns),
        }
        logger.info(
            "sync_completed",
            extra={"trace_id": run, "source_id": source, "result_count": len(seen)},
        )
        return report
