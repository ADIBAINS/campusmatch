from sqlalchemy import and_, func, select

from campusmatch.db.schema import jobs, revisions, worker_heartbeats
from campusmatch.db.core import epoch, utc
from campusmatch.ingest.version import NORMALIZER_VERSION

WORKER_STALE_AFTER = 60


def service_diagnostics(connection, build_revision, now=None):
    now = epoch() if now is None else now
    row = (
        connection.execute(
            select(worker_heartbeats).where(
                worker_heartbeats.c.service == "ingest"
            )
        )
        .mappings()
        .one_or_none()
    )
    stale_revisions = connection.scalar(
        select(func.count())
        .select_from(
            jobs.join(
                revisions,
                and_(
                    revisions.c.job_id == jobs.c.id,
                    revisions.c.revision == jobs.c.current_revision,
                ),
            )
        )
        .where(revisions.c.normalizer_version != NORMALIZER_VERSION)
    )
    if row is None:
        worker = {
            "status": "unknown",
            "started_at": None,
            "last_heartbeat_at": None,
            "age_seconds": None,
            "build_revision": None,
            "normalizer_version": None,
        }
    else:
        age = max(0, now - row["heartbeat_at"])
        worker = {
            "status": "stale" if age > WORKER_STALE_AFTER else "healthy",
            "started_at": utc(row["started_at"]),
            "last_heartbeat_at": utc(row["heartbeat_at"]),
            "age_seconds": age,
            "build_revision": row["build_revision"],
            "normalizer_version": row["normalizer_version"],
        }
    return {
        "build_revision": build_revision,
        "normalizer_version": NORMALIZER_VERSION,
        "outdated_revisions": stale_revisions or 0,
        "worker": worker,
    }
