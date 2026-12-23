"""Tests for the rate limits (NFR-SEC-04)."""

import logging
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient, Response
from redis.exceptions import RedisError
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.core.redis import get_redis
from app.main import app
from app.repositories.rate_limits import count_attempt
from app.services import auth as auth_service
from app.services import rate_limits

pytestmark = pytest.mark.anyio

LOGIN_URL = "/api/v1/auth/login"
SIGN_UP_URL = "/api/v1/auth/sign-up"
PASSWORD = "a-good-long-password"
# Written by hand from the requirement, not taken from the code.
MAX_ATTEMPTS = 5

SARA = "sara@example.com"
PROXY = "127.0.0.1"


async def attempt(client: AsyncClient, url: str, email: str, ip: str) -> Response:
    """One log-in or sign-up from this address, sent like our proxy sends it.

    The app runs behind uvicorn's own code for this header, as on a real server.
    """
    body = {"email": email, "password": PASSWORD}
    if url == SIGN_UP_URL:
        body["display_name"] = "Sara"
    # `client` is only used to have its database session and its clean Redis.
    transport = ASGITransport(
        app=ProxyHeadersMiddleware(app, trusted_hosts=PROXY),  # type: ignore[arg-type]
        client=(PROXY, 1234),
    )
    async with AsyncClient(transport=transport, base_url=client.base_url) as visitor:
        return await visitor.post(url, json=body, headers={"X-Forwarded-For": ip})


def address(number: int) -> str:
    return f"203.0.113.{number}"


def email(number: int) -> str:
    return f"person{number}@example.com"


@pytest.mark.parametrize("url", [LOGIN_URL, SIGN_UP_URL])
async def test_one_address_gets_five_attempts(client: AsyncClient, url: str) -> None:
    for number in range(MAX_ATTEMPTS):
        response = await attempt(client, url, email(number), address(1))
        assert response.status_code != 429

    refused = await attempt(client, url, email(6), address(1))

    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "too_many_requests"
    # Another address is not affected.
    other = await attempt(client, url, email(7), address(2))
    assert other.status_code != 429


@pytest.mark.parametrize("url", [LOGIN_URL, SIGN_UP_URL])
async def test_one_email_gets_five_attempts_from_all_addresses_together(
    client: AsyncClient, url: str
) -> None:
    for number in range(MAX_ATTEMPTS):
        response = await attempt(client, url, SARA, address(number))
        assert response.status_code != 429

    # Upper and lower case are the same account, so they share one counter.
    refused = await attempt(client, url, "SARA@example.com", address(6))

    assert refused.status_code == 429
    other = await attempt(client, url, email(1), address(6))
    assert other.status_code != 429


async def test_log_in_and_sign_up_are_counted_apart(client: AsyncClient) -> None:
    for _ in range(MAX_ATTEMPTS + 1):
        response = await attempt(client, LOGIN_URL, SARA, address(1))
    assert response.status_code == 429

    # Somebody who tried to log in too often can still create an account.
    assert (await attempt(client, SIGN_UP_URL, SARA, address(1))).status_code == 201


async def test_a_refused_log_in_does_not_check_the_password(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    checks = 0

    async def count_checks(password_hash: str, password: str) -> bool:
        nonlocal checks
        checks += 1
        return False

    monkeypatch.setattr(auth_service, "verify_password", count_checks)

    for _ in range(MAX_ATTEMPTS + 3):
        await attempt(client, LOGIN_URL, SARA, address(1))

    assert checks == MAX_ATTEMPTS


async def test_a_blocked_address_does_not_use_up_the_attempts_of_an_email(
    client: AsyncClient,
) -> None:
    for number in range(MAX_ATTEMPTS):
        await attempt(client, LOGIN_URL, email(number), address(1))
    for _ in range(MAX_ATTEMPTS):
        assert (await attempt(client, LOGIN_URL, SARA, address(1))).status_code == 429

    # Sara herself, from her own computer: a normal answer.
    assert (await attempt(client, LOGIN_URL, SARA, address(2))).status_code == 401


async def test_the_answer_says_how_long_to_wait(client: AsyncClient) -> None:
    for _ in range(MAX_ATTEMPTS + 1):
        response = await attempt(client, LOGIN_URL, SARA, address(1))

    seconds = int(response.headers["Retry-After"])
    assert 50 <= seconds <= 60
    assert response.json()["error"]["message"] == (
        f"Too many attempts. Please try again in {seconds} seconds."
    )


async def test_an_invented_address_is_not_believed(client: AsyncClient) -> None:
    # A visitor can send the header too. The proxy adds the real address behind it.
    for number in range(MAX_ATTEMPTS):
        await attempt(client, LOGIN_URL, email(number), f"{address(number)}, 198.51.100.7")

    refused = await attempt(client, LOGIN_URL, email(6), f"{address(6)}, 198.51.100.7")

    assert refused.status_code == 429


async def test_log_in_still_works_when_redis_is_down(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async def fail(*_: object) -> tuple[int, int]:
        raise RedisError("Redis is down")

    monkeypatch.setattr(rate_limits, "count_attempt", fail)

    with caplog.at_level(logging.ERROR, logger=rate_limits.logger.name):
        for _ in range(MAX_ATTEMPTS + 1):
            response = await attempt(client, LOGIN_URL, SARA, address(1))

    assert response.status_code == 401
    assert "rate limit not checked" in caplog.text
    # No personal details in the logs (NFR-OBS-02).
    assert SARA not in caplog.text


async def test_the_end_of_the_period_is_set_once(clean_redis: None) -> None:
    redis = get_redis()
    assert await count_attempt(redis, "test", timedelta(seconds=60)) == (1, 60)

    # A later attempt, even with a longer period, does not make the wait longer.
    assert await count_attempt(redis, "test", timedelta(seconds=600)) == (2, 60)


async def test_the_counter_starts_again_after_the_period(clean_redis: None) -> None:
    redis = get_redis()
    await count_attempt(redis, "test", timedelta(seconds=60))
    # Make Redis think that the minute is over.
    await redis.pexpire("rate_limit:test", 0)

    assert await count_attempt(redis, "test", timedelta(seconds=60)) == (1, 60)


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(1, "1 second"), (60, "60 seconds"), (61, "2 minutes"), (3600, "60 minutes")],
)
def test_the_wait_is_easy_to_read(seconds: int, text: str) -> None:
    assert rate_limits._as_text(seconds) == text
