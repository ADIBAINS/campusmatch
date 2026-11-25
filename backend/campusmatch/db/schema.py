from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    Column as C,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.types import UserDefinedType

from campusmatch.settings import DIMENSIONS

metadata = MetaData()


class Vector(UserDefinedType):
    cache_ok = True
    render_bind_cast = True

    def get_col_spec(self, **kw):
        return f"vector({DIMENSIONS})"

    def bind_processor(self, dialect):
        return lambda value: (
            None if value is None else "[" + ",".join(map(str, value)) + "]"
        )


def table(name, *columns):
    return Table(name, metadata, *columns)


def pk():
    return C("id", String(160), primary_key=True)


def time(name, **kwargs):
    return C(name, BigInteger, **kwargs)


def fk(name, target, **kwargs):
    return C(name, String(160), ForeignKey(target, ondelete="CASCADE"), **kwargs)


sources = table(
    "sources",
    pk(),
    C("provider", String(32), nullable=False),
    C("board", String(100), nullable=False),
    C("mode", String(12), nullable=False),
    C("enabled", Boolean, nullable=False, default=True),
    time("last_complete_at"),
    time("created_at", nullable=False),
    UniqueConstraint("provider", "board", "mode"),
)
sync_runs = table(
    "sync_runs",
    pk(),
    fk("source_id", "sources.id", nullable=False),
    time("started_at", nullable=False),
    time("finished_at"),
    C("outcome", String(24), nullable=False),
    C("complete", Boolean, nullable=False, default=False),
    C("count", Integer),
    C("error", String(100)),
)
jobs = table(
    "jobs",
    pk(),
    fk("source_id", "sources.id", nullable=False),
    C("external_id", String(100), nullable=False),
    C("current_revision", Integer),
    C("active", Boolean, nullable=False),
    time("first_seen", nullable=False),
    time("last_seen", nullable=False),
    C("misses", Integer, nullable=False, default=0),
    UniqueConstraint("source_id", "external_id"),
    ForeignKeyConstraint(
        ["id", "current_revision"],
        ["job_revisions.job_id", "job_revisions.revision"],
        name="fk_jobs_current_revision",
        use_alter=True,
    ).ddl_if(dialect="postgresql"),
)
revisions = table(
    "job_revisions",
    fk("job_id", "jobs.id", primary_key=True),
    C("revision", Integer, primary_key=True),
    C("hash", String(64), nullable=False),
    C("normalizer_version", String(32), nullable=False, server_default="legacy"),
    C("text", Text, nullable=False),
    time("created_at", nullable=False),
    C("title", Text, nullable=False),
    C("company", Text, nullable=False),
    C("url", Text, nullable=False),
    C("role", String(40), nullable=False),
    C("job_type", String(24), nullable=False),
    C("pay_status", String(20), nullable=False),
    C("pay_min", Integer),
    C("pay_max", Integer),
    C("currency", String(3)),
    C("period", String(12)),
    C("seniority", String(20), nullable=False, default="unknown"),
    C("source_fields", JSON),
    C("board_fields", JSON),
    C("technical_status", String(20)),
    time("source_created_at"),
    C("search_aliases", Text, nullable=False),
    C("search_vector", Text().with_variant(TSVECTOR(), "postgresql")),
    C("source_reference", JSON, nullable=False),
)
worker_heartbeats = table(
    "worker_heartbeats",
    C("service", String(24), primary_key=True),
    C("build_revision", String(64), nullable=False),
    C("normalizer_version", String(32), nullable=False),
    time("started_at", nullable=False),
    time("heartbeat_at", nullable=False),
)


def revision_table(name, *fields):
    return table(
        name,
        C("job_id", String(160), primary_key=True),
        C("revision", Integer, primary_key=True),
        *fields,
        ForeignKeyConstraint(
            ["job_id", "revision"],
            ["job_revisions.job_id", "job_revisions.revision"],
            ondelete="CASCADE",
        ),
    )


locations = revision_table(
    "job_locations",
    C("mode", String(12), primary_key=True),
    C("place", String(100), primary_key=True),
)
skills = revision_table("job_skills", C("skill", String(50), primary_key=True))
eligibility = revision_table(
    "eligibility_rules",
    C("year", Integer, primary_key=True),
    C("allowed", Boolean, nullable=False),
)
evidence = revision_table(
    "evidence",
    C("field", String(24), primary_key=True),
    C("start", Integer, primary_key=True),
    C("end", Integer, nullable=False),
    C("quote", Text, nullable=False),
    C("source_kind", String(24), nullable=False, default="legacy_unknown"),
)
link_checks = revision_table(
    "posting_link_checks",
    C("status", String(12), nullable=False),
    time("checked_at", nullable=False),
)
embeddings = revision_table(
    "embeddings",
    C("model", String(150), primary_key=True),
    C("dimensions", Integer, nullable=False),
    C("vector", JSON().with_variant(Vector(), "postgresql"), nullable=False),
)
tasks = table(
    "tasks",
    pk(),
    fk("job_id", "jobs.id"),
    C("revision", Integer),
    C("model", String(150)),
    C("telegram_update_id", BigInteger, ForeignKey("channel_updates.id", name="fk_tasks_telegram_update", ondelete="CASCADE"), unique=True),
    C("state", String(20), nullable=False),
    C("attempts", Integer, nullable=False, default=0),
    time("next_attempt", nullable=False),
    C("owner_token", String(50)),
    time("lease_until"),
    C("error", String(100)),
    C("replay_reason", String(250)),
    UniqueConstraint("job_id", "revision", "model"),
    ForeignKeyConstraint(
        ["job_id", "revision"],
        ["job_revisions.job_id", "job_revisions.revision"],
        ondelete="CASCADE",
    ),
)
sessions = table(
    "sessions",
    pk(),
    time("expires_at", nullable=False),
    time("rate_window", nullable=False),
    C("rate_count", Integer, nullable=False, default=0),
)
auth_accounts = table(
    "auth_accounts",
    C("account_id", String(32), primary_key=True),
    C("username", String(32), unique=True),
    C("email", String(254), unique=True),
    time("email_verified_at"),
    fk("owner", "sessions.id", nullable=False, unique=True),
    C("password_hash", String(128), nullable=False),
)
auth_sessions = table(
    "auth_sessions",
    pk(),
    C("account_id", String(32), ForeignKey("auth_accounts.account_id", ondelete="CASCADE"), nullable=False),
    time("expires_at", nullable=False),
)
auth_tokens = table(
    "auth_tokens",
    C("token_hash", String(64), primary_key=True),
    C("account_id", String(32), ForeignKey("auth_accounts.account_id", ondelete="CASCADE"), nullable=False),
    C("purpose", String(32), nullable=False),
    time("expires_at", nullable=False),
)
auth_attempts = table(
    "auth_attempts",
    C("bucket", String(64), primary_key=True),
    C("window", BigInteger, primary_key=True),
    C("count", Integer, nullable=False),
)
telegram_links = table(
    "telegram_links",
    C("account_id", String(32), ForeignKey("auth_accounts.account_id", ondelete="CASCADE"), primary_key=True),
    C("code_hash", String(64), nullable=False, unique=True),
    time("expires_at", nullable=False),
)
profiles = table(
    "profiles",
    fk("owner", "sessions.id", primary_key=True),
    C("preferences", JSON, nullable=False),
    time("consented_at", nullable=False),
    C("digest_enabled", Boolean, nullable=False, server_default=false()),
    C("digest_email", Boolean, nullable=False, server_default=false()),
)
email_digest_deliveries = table(
    "email_digest_deliveries",
    fk("owner", "profiles.owner", primary_key=True),
    C("day", Date, primary_key=True),
    C("mode", String(12), primary_key=True),
    C("status", String(12), nullable=False),
    time("sent_at"),
)
digests = table(
    "digests",
    fk("owner", "profiles.owner", primary_key=True),
    C("day", Date, primary_key=True),
    C("mode", String(12), primary_key=True),
    C("matches", JSON, nullable=False),
)
conversations = table(
    "conversations",
    pk(),
    fk("owner", "sessions.id", nullable=False),
    C("version", Integer, nullable=False, default=0),
    C("state", JSON, nullable=False),
    time("created_at", nullable=False),
)
turns = table(
    "turns",
    pk(),
    fk("conversation_id", "conversations.id", nullable=False),
    C("client_request_id", String(80), nullable=False),
    C("payload_hash", String(64), nullable=False),
    C("message", Text, nullable=False),
    C("version", Integer),
    C("lease_token", String(64)),
    time("lease_until"),
    C("trace", JSON),
    C("displayed", JSON),
    C("response", JSON),
    UniqueConstraint("conversation_id", "client_request_id"),
)
feedback = table(
    "feedback",
    fk("owner", "sessions.id", primary_key=True),
    fk("job_id", "jobs.id", primary_key=True),
    C("state", String(10), nullable=False),
    C("reason", String(40)),
    time("created_at", nullable=False),
)
channel_identities = table(
    "channel_identities",
    C("provider", String(24), primary_key=True),
    C("external_user_id", BigInteger, primary_key=True),
    fk("owner_id", "sessions.id", nullable=False, unique=True),
    C("chat_id", BigInteger, nullable=False),
    time("consent_at"),
    C("state", String(12), nullable=False),
    C("conversation_id", String(160)),
    C("version", Integer, nullable=False, default=0),
    C("send_after_ms", BigInteger, nullable=False, default=0),
)
channel_updates = table(
    "channel_updates",
    C("id", BigInteger, primary_key=True, autoincrement=False),
    fk("owner_id", "channel_identities.owner_id", nullable=False),
    C("event", JSON, nullable=False),
    C("reply", JSON),
    C("next_part", Integer, nullable=False, default=0),
    C("turn_day", Integer),
)
channel_callbacks = table(
    "channel_callbacks",
    pk(),
    fk("owner_id", "channel_identities.owner_id", nullable=False),
    C("action", JSON, nullable=False),
    time("expires_at", nullable=False),
)
eval_runs = table(
    "eval_runs",
    pk(),
    C("mode", String(30), nullable=False),
    time("created_at", nullable=False),
    C("config", JSON, nullable=False),
    C("metrics", JSON, nullable=False),
)

Index(
    "ix_jobs_source_active_last_seen", jobs.c.source_id, jobs.c.active, jobs.c.last_seen
)
Index("ix_location_lookup", locations.c.mode, locations.c.place, locations.c.job_id)
Index(
    "ix_location_office_lookup",
    locations.c.mode,
    func.lower(locations.c.place),
    locations.c.job_id,
)
Index("ix_skill_lookup", skills.c.skill, skills.c.job_id)
Index("ix_owner_feedback", feedback.c.owner, feedback.c.state, feedback.c.job_id)
Index("ix_owner_conversations", conversations.c.owner)
Index("ix_auth_session_account_id", auth_sessions.c.account_id)
Index("ix_turn_version", turns.c.conversation_id, turns.c.version)
Index("ix_task_claim", tasks.c.state, tasks.c.next_attempt, tasks.c.lease_until)
Index("ix_channel_update_owner", channel_updates.c.owner_id, channel_updates.c.id)
Index("ix_channel_callback_owner", channel_callbacks.c.owner_id)
Index("ix_sync_source", sync_runs.c.source_id, sync_runs.c.started_at)
Index("ix_weighted_search", revisions.c.search_vector, postgresql_using="gin").ddl_if(
    dialect="postgresql"
)
