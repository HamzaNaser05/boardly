"""Tests for the request ID and the one-line-per-request log (NFR-OBS-01, NFR-OBS-02)."""

import json
import logging
import sys
import uuid

import pytest
from httpx import AsyncClient

from app.core.logging_config import JsonFormatter
from app.core.request_id import MAX_REQUEST_ID_LENGTH, choose_request_id, request_id_var

pytestmark = pytest.mark.anyio


async def test_every_response_gets_a_new_request_id(client: AsyncClient) -> None:
    first = (await client.get("/health/live")).headers["X-Request-ID"]
    second = (await client.get("/health/live")).headers["X-Request-ID"]

    uuid.UUID(first)  # fails if it is not a valid UUID
    assert first != second


async def test_a_safe_request_id_from_the_client_is_kept(client: AsyncClient) -> None:
    response = await client.get("/health/live", headers={"X-Request-ID": "abc-123"})

    assert response.headers["X-Request-ID"] == "abc-123"


@pytest.mark.parametrize(
    "unsafe",
    [
        "",  # empty
        "a" * (MAX_REQUEST_ID_LENGTH + 1),  # one character too long
        'x", "level": "fake',  # tries to inject JSON into the log line
        "has space",
    ],
)
def test_an_unsafe_request_id_is_replaced(unsafe: str) -> None:
    chosen = choose_request_id(unsafe)

    assert chosen != unsafe
    uuid.UUID(chosen)


def test_a_request_id_at_the_length_limit_is_kept() -> None:
    longest = "a" * MAX_REQUEST_ID_LENGTH

    assert choose_request_id(longest) == longest


async def test_one_log_line_per_request(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.request"):
        await client.get("/health/live?token=secret-value")

    records = [r for r in caplog.records if r.name == "app.request"]
    assert len(records) == 1
    line = json.loads(JsonFormatter().format(records[0]))

    assert line["message"] == "request"
    assert line["level"] == "INFO"
    assert line["method"] == "GET"
    assert line["path"] == "/health/live"
    assert line["status"] == 200
    assert isinstance(line["duration_ms"], float)
    assert line["user_id"] is None
    # The query string can hold tokens, so it is never logged (NFR-OBS-02).
    assert "secret-value" not in json.dumps(line)


def test_log_line_includes_the_current_request_id() -> None:
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "hello", None, None)

    token = request_id_var.set("abc-123")
    try:
        line = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)

    assert line["request_id"] == "abc-123"


def test_log_line_is_json_with_the_traceback() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.LogRecord(
            "test", logging.ERROR, __file__, 1, "failed", None, exc_info=sys.exc_info()
        )

    line = json.loads(JsonFormatter().format(record))

    assert line["level"] == "ERROR"
    assert line["message"] == "failed"
    assert "ValueError: boom" in line["exception"]
