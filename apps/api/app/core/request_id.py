"""The request ID: a unique ID for each request, used in error bodies and log lines.

It is kept in a ContextVar: a variable that has its own value for each request,
even when many requests run at the same time.
"""

import re
import uuid
from contextvars import ContextVar

REQUEST_ID_HEADER = "X-Request-ID"

# None outside a request (e.g. while the app starts).
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

MAX_REQUEST_ID_LENGTH = 64

# What we accept from a client's X-Request-ID header: letters, digits, "-", "_" and ".",
# at most MAX_REQUEST_ID_LENGTH characters. Anything else could break or fake our log lines,
# so we replace it.
_SAFE_REQUEST_ID = re.compile(rf"[A-Za-z0-9._-]{{1,{MAX_REQUEST_ID_LENGTH}}}")


def get_request_id() -> str | None:
    """Return the current request's ID."""
    return request_id_var.get()


def choose_request_id(header_value: str | None) -> str:
    """Keep the client's ID if it is safe, otherwise make a new one."""
    if header_value is not None and _SAFE_REQUEST_ID.fullmatch(header_value):
        return header_value
    return str(uuid.uuid4())
