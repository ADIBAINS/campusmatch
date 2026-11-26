from dataclasses import dataclass
from datetime import UTC, datetime
from ipaddress import ip_network
from pathlib import Path
import os
from urllib.parse import urlsplit

from dotenv import load_dotenv
from campusmatch.ingest.board_config import BUNDLED_CATALOG

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
FIXTURE_TIME = datetime(2026, 1, 15, 12, tzinfo=UTC)
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_REVISION = "c9745ed1d9f207416be6d2e6f8de32d1f16199bf"
DIMENSIONS = 384


def env(name, default):
    return os.getenv(name, default)


@dataclass(frozen=True)
class Settings:
    database_url: str = env("DATABASE_URL", f"sqlite:///{ROOT / '.state/fixture.db'}")
    build_revision: str = env(
        "CAMPUSMATCH_BUILD_REVISION", env("GITHUB_SHA", "unknown")
    )[:64]
    secret: str = env("SESSION_SECRET", "local-development-campusmatch-change-me")
    origin: str = env("PUBLIC_ORIGIN", "http://localhost:3000")
    origin_aliases: tuple[str, ...] = tuple(
        alias.strip() for alias in env("PUBLIC_ORIGIN_ALIASES", "").split(",") if alias.strip()
    )
    trusted_proxies: tuple[str, ...] = tuple(
        proxy.strip() for proxy in env("TRUSTED_PROXIES", "").split(",") if proxy.strip()
    )
    resend_api_key: str = env("RESEND_API_KEY", "")
    resend_from_email: str = env("RESEND_FROM_EMAIL", "")
    secure_cookie: bool = env("SECURE_COOKIE", "false") == "true"
    data_mode: str = env("DATA_MODE", "fixture")
    agent_mode: str = env("AGENT_MODE", "fixture")
    api_key: str = env("PROVIDER_API_KEY", "") or env("OPENAI_API_KEY", "")
    model: str = env("MODEL_ID", "") or env("OPENAI_MODEL", "gpt-4.1-mini-2025-04-14")
    spend_ceiling: str = env("SPEND_CEILING_USD", "")
    agent_timeout: float = float(env("AGENT_TIMEOUT", "12"))
    max_output_tokens: int = int(env("AGENT_MAX_OUTPUT_TOKENS", "400"))
    freshness_hours: int = int(env("FRESHNESS_HOURS", "48"))
    verification_threshold: int = int(env("VERIFICATION_THRESHOLD", "50"))
    old_posting_warning_days: int = int(env("OLD_POSTING_WARNING_DAYS", "180"))
    ashby_boards: tuple = tuple(
        filter(None, (x.strip() for x in env("ASHBY_BOARDS", "").split(",")))
    )
    source_catalog: str = env("SOURCE_CATALOG", "") or str(BUNDLED_CATALOG)
    source_refresh_hours: int = int(env("SOURCE_REFRESH_HOURS", "6"))
    source_timeout: float = float(env("SOURCE_TIMEOUT", "15"))
    boards: tuple = tuple(
        filter(None, (x.strip() for x in env("GREENHOUSE_BOARDS", "").split(",")))
    )
    lever_boards: tuple = tuple(
        filter(None, (x.strip() for x in env("LEVER_BOARDS", "").split(",")))
    )
    lever_eu_boards: tuple = tuple(
        filter(None, (x.strip() for x in env("LEVER_EU_BOARDS", "").split(",")))
    )
    trace: bool = env("DEMO_TRACE", "true") == "true"
    ranker: str = env("RANKER", "auto")
    embedding_mode: str = env("EMBEDDING_MODE", "off")
    model_cache: str = env("EMBEDDING_CACHE", str(ROOT / ".state/models"))
    fusion_weight: float = float(env("FUSION_WEIGHT", ".85"))
    reason_rerank: bool = env("REASON_RERANK", "false") == "true"
    search_as_of: datetime | None = None

    def __post_init__(self):
        if bool(self.resend_api_key) != bool(self.resend_from_email):
            raise ValueError(
                "Set both RESEND_API_KEY and RESEND_FROM_EMAIL to enable email delivery"
            )
        try:
            for proxy in self.trusted_proxies:
                ip_network(proxy, strict=False)
        except ValueError as error:
            raise ValueError("TRUSTED_PROXIES must contain IP addresses or CIDR ranges") from error
        for origin in self.origin_aliases:
            url = urlsplit(origin)
            if (
                url.scheme not in {"http", "https"}
                or (self.secure_cookie and url.scheme != "https")
                or not url.hostname
                or url.username is not None
                or origin != f"{url.scheme}://{url.netloc}"
                or any(char.isspace() or char in "*\\@" for char in origin)
            ):
                raise ValueError("PUBLIC_ORIGIN_ALIASES entries must be exact web origins")
        if self.data_mode not in {"fixture", "live"} or self.agent_mode not in {
            "fixture",
            "openai",
        }:
            raise ValueError("Choose fixture/live data and fixture/openai agent mode")
        if self.secure_cookie and (
            len(self.secret) < 32 or self.secret.startswith("local-development")
        ):
            raise ValueError(
                "Set a unique SESSION_SECRET of at least 32 characters for HTTPS"
            )
        if self.database_url.startswith("sqlite") and self.data_mode == "live":
            raise ValueError("Live mode requires PostgreSQL with pgvector")
        if self.source_catalog and self.data_mode == "live":
            from campusmatch.ingest.board_config import BOARD_SETTINGS, load_boards

            boards = load_boards(self.source_catalog, {
                provider: getattr(self, attribute) for provider, attribute in BOARD_SETTINGS.items()
            })
            for provider, attribute in BOARD_SETTINGS.items():
                object.__setattr__(self, attribute, boards[provider])
        if self.ranker not in {
            "auto",
            "keyword",
            "vector",
            "hybrid",
            "personalized",
            "cross_encoder",
        }:
            raise ValueError("Unknown ranker")
        if not 0 <= self.fusion_weight <= 1:
            raise ValueError("FUSION_WEIGHT must be between zero and one")
        if not 16 <= self.verification_threshold <= 100:
            raise ValueError("VERIFICATION_THRESHOLD must be between 16 and 100")
        if not 1 <= self.source_refresh_hours <= 24:
            raise ValueError("SOURCE_REFRESH_HOURS must be between 1 and 24.")
        if self.old_posting_warning_days < 1:
            raise ValueError("OLD_POSTING_WARNING_DAYS must be positive")

    def search_time(self):
        if self.search_as_of is not None:
            return self.search_as_of
        return FIXTURE_TIME if self.data_mode == "fixture" else datetime.now(UTC)
