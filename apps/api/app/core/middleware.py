"""Code that runs around every request.

For each request it:
1. picks the request ID and makes it available to the rest of the code,
2. turns an unexpected bug into a 500 response in our error format,
3. writes one log line (method, path, status, duration...),
4. adds the X-Request-ID header to the response.
"""

import logging
import time

from fastapi import Request, Response
from starlette.middleware.base import RequestResponseEndpoint

from app.core.errors import internal_error_response
from app.core.request_id import REQUEST_ID_HEADER, choose_request_id, request_id_var

logger = logging.getLogger("app.request")

MS_PER_SECOND = 1000
# Decimal places kept in duration_ms, e.g. 12.3.
DURATION_DECIMALS = 1


async def request_context_middleware(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    request_id = choose_request_id(request.headers.get(REQUEST_ID_HEADER))
    token = request_id_var.set(request_id)
    start = time.perf_counter()
    try:
        try:
            response = await call_next(request)
        except Exception:
            # A bug we did not expect. The traceback goes to the log only.
            logger.exception("unhandled error")
            response = internal_error_response()

        duration_ms = round((time.perf_counter() - start) * MS_PER_SECOND, DURATION_DECIMALS)
        logger.info(
            "request",
            extra={
                "data": {
                    "method": request.method,
                    # The path only, without "?...": query strings can hold tokens.
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                    # Set by the log-in code from M1 on; None until then.
                    "user_id": getattr(request.state, "user_id", None),
                }
            },
        )
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
    finally:
        # Forget the ID, so it cannot leak into the next request.
        request_id_var.reset(token)
