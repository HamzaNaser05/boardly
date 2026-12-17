"""Logs as JSON: one JSON object per line (NFR-OBS-01).

JSON logs are easy to search and filter by a program, e.g. "all 500 errors"
or "everything for request ID X". Python's built-in logging module does the work;
we only change how each line looks.

Never log passwords, tokens or request bodies (NFR-OBS-02).
"""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from app.core.request_id import get_request_id


class JsonFormatter(logging.Formatter):
    """Turns one log record into one line of JSON."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": get_request_id(),
        }
        # Extra fields passed as: logger.info("...", extra={"data": {...}})
        data = getattr(record, "data", None)
        if isinstance(data, dict):
            entry.update(data)
        # The traceback, when the line was logged with logger.exception(...)
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def setup_logging(level: str = "INFO") -> None:
    """Send all logs to the terminal (stdout) as JSON."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)

    # Uvicorn (the server) has its own loggers. Make them use our JSON format too.
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
    # Uvicorn's access log would repeat our request line in plain text, so turn it off.
    logging.getLogger("uvicorn.access").disabled = True
