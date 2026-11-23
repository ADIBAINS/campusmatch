from datetime import UTC, datetime
import json
import logging


class LogFormatter(logging.Formatter):
    def format(self, record):
        details = {
            key: getattr(record, key)
            for key in (
                "trace_id",
                "operation",
                "mode",
                "result_count",
                "source_id",
                "error_type",
            )
            if hasattr(record, key)
        }
        return json.dumps(
            {
                "time": datetime.now(UTC).isoformat(),
                "level": record.levelname,
                "event": record.getMessage(),
                **details,
            }
        )


def configure_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(LogFormatter())
    logger = logging.getLogger("campusmatch")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
