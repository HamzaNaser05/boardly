"""Tests for email verification (FR-AUTH-07, FR-AUTH-08, FR-AUTH-09, FR-AUTH-11, NFR-SEC-10).

No test sends a real email: `send_email` is replaced by a fake that remembers the
messages, and the SMTP code itself is tested with a fake smtplib.SMTP.
"""

import json
import logging
import re
import smtplib
import ssl
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import email as email_module
from app.core.config import get_settings
from app.core.email import SMTP_TIMEOUT_SECONDS, EmailSendError, send_email
from app.core.email_templates import format_moment
from app.core.logging_config import JsonFormatter
from app.core.redis import get_redis
from app.core.security import hash_password
from app.core.tokens import (
    VERIFICATION_TOKEN_LIFETIME,
    create_access_token,
    hash_link_token,
)
from app.models.user import User
from app.repositories.users import create_user
from app.repositories.verification_tokens import COOLDOWN_KEY_PREFIX, TOKEN_KEY_PREFIX
from app.services import verification as verification_service

pytestmark = pytest.mark.anyio

SEND_URL = "/api/v1/auth/send-verification-email"
VERIFY_URL = "/api/v1/auth/verify-email"
ME_URL = "/api/v1/users/me"
EMAIL = "hamza@example.com"


@dataclass
class SentEmail:
    to: str
    subject: str
    text: str
    html: str | None

    @property
    def token(self) -> str:
        """The token inside the link of the email."""
        match = re.search(r"/verify-email\?token=(\S+)", self.text)
        assert match is not None, "the email has no verification link"
        return match.group(1)


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[SentEmail]:
    """Replaces the real sender: emails are collected here instead of being sent."""
    sent: list[SentEmail] = []

    async def fake_send_email(to: str, subject: str, text: str, html: str | None = None) -> None:
        sent.append(SentEmail(to, subject, text, html))

    monkeypatch.setattr(verification_service, "send_email", fake_send_email)
    return sent


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    return await create_user(
        db_session,
        email=EMAIL,
        password_hash=await hash_password("a-good-long-password"),
        display_name="Hamza",
    )


def auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def request_email(client: AsyncClient, user: User) -> None:
    response = await client.post(SEND_URL, headers=auth(user))
    assert response.status_code == 204


# --- Sending the email ----------------------------------------------------------------


async def test_a_new_account_starts_unverified(user: User) -> None:
    assert user.is_verified is False
    assert user.verified_at is None


async def test_the_email_goes_to_the_user_with_a_link(
    client: AsyncClient, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)

    assert len(outbox) == 1
    assert outbox[0].to == EMAIL
    assert outbox[0].subject == "Verify your Boardly account"
    assert f"{get_settings().frontend_url}/verify-email?token=" in outbox[0].text
    assert "Hamza" in outbox[0].text


async def test_only_the_hash_of_the_token_is_kept_in_redis(
    client: AsyncClient, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)
    token = outbox[0].token

    redis = get_redis()
    keys = [key.decode() async for key in redis.scan_iter(f"{TOKEN_KEY_PREFIX}*")]
    assert keys == [TOKEN_KEY_PREFIX + hash_link_token(token)]
    assert token not in keys[0]
    assert (await redis.get(keys[0])) == str(user.id).encode()


async def test_the_token_expires_after_24_hours(
    client: AsyncClient, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)

    key = TOKEN_KEY_PREFIX + hash_link_token(outbox[0].token)
    seconds_left = await get_redis().ttl(key)
    assert 0 < seconds_left <= VERIFICATION_TOKEN_LIFETIME.total_seconds()
    assert seconds_left > VERIFICATION_TOKEN_LIFETIME.total_seconds() - 60


async def test_sending_needs_a_logged_in_user(client: AsyncClient, outbox: list[SentEmail]) -> None:
    response = await client.post(SEND_URL)

    assert response.status_code == 401
    assert outbox == []


async def test_a_verified_user_gets_409_and_no_email(
    client: AsyncClient, db_session: AsyncSession, user: User, outbox: list[SentEmail]
) -> None:
    user.is_verified = True
    await db_session.flush()

    response = await client.post(SEND_URL, headers=auth(user))

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_verified"
    assert outbox == []


async def test_asking_again_within_a_minute_is_429(
    client: AsyncClient, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)

    response = await client.post(SEND_URL, headers=auth(user))

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "too_many_requests"
    assert len(outbox) == 1


async def test_the_user_can_ask_again_when_the_cooldown_is_over(
    client: AsyncClient, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)
    # Instead of waiting a minute, make Redis forget the cooldown.
    await get_redis().delete(f"{COOLDOWN_KEY_PREFIX}{user.id}")

    await request_email(client, user)

    assert len(outbox) == 2


async def test_the_cooldown_lasts_one_minute(
    client: AsyncClient, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)

    seconds_left = await get_redis().ttl(f"{COOLDOWN_KEY_PREFIX}{user.id}")
    assert 0 < seconds_left <= verification_service.RESEND_COOLDOWN_SECONDS


async def test_a_failed_send_is_503_and_lets_the_user_try_again(
    client: AsyncClient, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken_send_email(to: str, subject: str, text: str, html: str | None = None) -> None:
        raise EmailSendError("The mail server is down.")

    monkeypatch.setattr(verification_service, "send_email", broken_send_email)

    response = await client.post(SEND_URL, headers=auth(user))

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "email_unavailable"
    # No unused token is left behind, and there is no cooldown: they can try again now.
    assert [key async for key in get_redis().scan_iter("*")] == []


async def test_the_token_and_link_never_appear_in_the_logs(
    client: AsyncClient, user: User, outbox: list[SentEmail], caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        await request_email(client, user)
        await client.post(VERIFY_URL, json={"token": outbox[0].token})

    assert outbox[0].token not in caplog.text


async def test_a_send_failure_is_logged_with_the_user_id_only(
    client: AsyncClient,
    user: User,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def broken_send_email(to: str, subject: str, text: str, html: str | None = None) -> None:
        raise EmailSendError("The mail server is down.")

    monkeypatch.setattr(verification_service, "send_email", broken_send_email)

    with caplog.at_level(logging.ERROR, logger=verification_service.logger.name):
        await client.post(SEND_URL, headers=auth(user))

    record = next(r for r in caplog.records if r.levelno == logging.ERROR)
    assert json.loads(JsonFormatter().format(record))["user_id"] == str(user.id)


async def test_the_email_has_a_text_and_an_html_version_with_the_same_link(
    client: AsyncClient, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)

    html = outbox[0].html
    assert html is not None
    assert f'href="{get_settings().frontend_url}/verify-email?token={outbox[0].token}"' in html


async def test_the_email_says_when_it_was_sent_and_when_it_expires(
    client: AsyncClient, user: User, outbox: list[SentEmail]
) -> None:
    before = datetime.now(UTC).replace(second=0, microsecond=0)

    await request_email(client, user)

    # The email shows minutes only, so the sent time is the minute of the request
    # (or the next one, if the minute changed during the request).
    sent_options = {format_moment(before), format_moment(before + timedelta(minutes=1))}
    expires_options = {
        format_moment(before + VERIFICATION_TOKEN_LIFETIME),
        format_moment(before + VERIFICATION_TOKEN_LIFETIME + timedelta(minutes=1)),
    }
    assert any(f"Sent:    {moment}" in outbox[0].text for moment in sent_options)
    assert any(f"Expires: {moment}" in outbox[0].text for moment in expires_options)


# --- Using the link -----------------------------------------------------------------------


async def test_the_link_verifies_the_account(
    client: AsyncClient, db_session: AsyncSession, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)

    response = await client.post(VERIFY_URL, json={"token": outbox[0].token})

    assert response.status_code == 204
    await db_session.refresh(user)
    assert user.is_verified is True
    assert user.verified_at is not None
    me = await client.get(ME_URL, headers=auth(user))
    assert me.json()["is_verified"] is True


async def test_the_link_works_only_once(
    client: AsyncClient, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)
    token = outbox[0].token

    first = await client.post(VERIFY_URL, json={"token": token})
    second = await client.post(VERIFY_URL, json={"token": token})

    assert first.status_code == 204
    assert second.status_code == 400
    assert second.json()["error"]["code"] == "invalid_token"


async def test_a_made_up_token_is_400(client: AsyncClient) -> None:
    response = await client.post(VERIFY_URL, json={"token": "made-up-token"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_token"


async def test_an_expired_token_is_400(
    client: AsyncClient, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)
    # Redis deletes a key when its time is up. Here we delete it ourselves.
    await get_redis().delete(TOKEN_KEY_PREFIX + hash_link_token(outbox[0].token))

    response = await client.post(VERIFY_URL, json={"token": outbox[0].token})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_token"


async def test_an_empty_token_is_422(client: AsyncClient) -> None:
    response = await client.post(VERIFY_URL, json={"token": ""})

    assert response.status_code == 422


async def test_the_link_for_a_deleted_user_is_400(
    client: AsyncClient, db_session: AsyncSession, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)
    await db_session.delete(user)
    await db_session.flush()

    response = await client.post(VERIFY_URL, json={"token": outbox[0].token})

    assert response.status_code == 400


async def test_a_second_link_keeps_the_first_verified_at(
    client: AsyncClient, db_session: AsyncSession, user: User, outbox: list[SentEmail]
) -> None:
    await request_email(client, user)
    await get_redis().delete(f"{COOLDOWN_KEY_PREFIX}{user.id}")
    await request_email(client, user)
    await client.post(VERIFY_URL, json={"token": outbox[0].token})
    await db_session.refresh(user)
    verified_at = user.verified_at

    response = await client.post(VERIFY_URL, json={"token": outbox[1].token})

    assert response.status_code == 204
    await db_session.refresh(user)
    assert user.verified_at == verified_at


async def test_verifying_needs_no_login(
    client: AsyncClient, user: User, outbox: list[SentEmail]
) -> None:
    # The link may be opened in another browser, where nobody is logged in.
    await request_email(client, user)

    response = await client.post(VERIFY_URL, json={"token": outbox[0].token})

    assert response.status_code == 204


async def test_a_token_of_an_unknown_user_is_400(client: AsyncClient) -> None:
    token = "a-valid-looking-token"
    await get_redis().set(TOKEN_KEY_PREFIX + hash_link_token(token), str(uuid.uuid4()))

    response = await client.post(VERIFY_URL, json={"token": token})

    assert response.status_code == 400


# --- The SMTP sender (no real connection) ------------------------------------------------------


class FakeSMTP:
    """Stands in for smtplib.SMTP and remembers what the code did with it."""

    instances: list["FakeSMTP"] = []
    fail_on_connect = False

    def __init__(self, host: str, port: int, timeout: float) -> None:
        if FakeSMTP.fail_on_connect:
            raise ConnectionRefusedError("nobody is listening")
        self.host, self.port, self.timeout = host, port, timeout
        self.calls: list[str] = []
        self.login_args: tuple[str, str] | None = None
        self.message: Any = None
        self.tls_context: ssl.SSLContext | None = None
        FakeSMTP.instances.append(self)

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def starttls(self, *, context: ssl.SSLContext | None = None) -> None:
        self.calls.append("starttls")
        self.tls_context = context

    def login(self, user: str, password: str) -> None:
        self.calls.append("login")
        self.login_args = (user, password)

    def send_message(self, message: Any) -> None:
        self.calls.append("send")
        self.message = message


@pytest.fixture
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeSMTP]:
    FakeSMTP.instances = []
    FakeSMTP.fail_on_connect = False
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    return FakeSMTP


async def test_the_sender_builds_a_plain_email(fake_smtp: type[FakeSMTP]) -> None:
    await send_email("to@example.com", "Hello", "Body text")

    smtp = fake_smtp.instances[0]
    settings = get_settings()
    assert (smtp.host, smtp.port, smtp.timeout) == (
        settings.smtp_host,
        settings.smtp_port,
        SMTP_TIMEOUT_SECONDS,
    )
    assert smtp.message["To"] == "to@example.com"
    assert smtp.message["From"] == settings.mail_from
    assert smtp.message["Subject"] == "Hello"
    assert smtp.message.get_content().strip() == "Body text"
    # Mailpit settings: no encryption and no password.
    assert smtp.calls == ["send"]


async def test_the_sender_adds_the_html_version_next_to_the_text(
    fake_smtp: type[FakeSMTP],
) -> None:
    await send_email("to@example.com", "Hello", "Plain text", "<p>Fancy <b>html</b></p>")

    message = fake_smtp.instances[0].message
    assert message.get_content_type() == "multipart/alternative"
    text_part, html_part = message.get_payload()
    assert text_part.get_content_type() == "text/plain"
    assert html_part.get_content_type() == "text/html"
    assert "<b>html</b>" in html_part.get_content()


async def test_the_sender_uses_tls_and_a_password_for_gmail(
    fake_smtp: type[FakeSMTP], monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_use_tls", True)
    monkeypatch.setattr(settings, "smtp_user", "me@gmail.com")
    monkeypatch.setattr(settings, "smtp_password", type(settings.smtp_password)("app-password"))

    await send_email("to@example.com", "Hello", "Body")

    smtp = fake_smtp.instances[0]
    # The connection must be encrypted before the password is sent.
    assert smtp.calls == ["starttls", "login", "send"]
    assert smtp.login_args == ("me@gmail.com", "app-password")
    # And the server must prove who it is. Otherwise anybody on the same network could pretend
    # to be Gmail and read the password.
    assert smtp.tls_context is not None
    assert smtp.tls_context.verify_mode is ssl.CERT_REQUIRED
    assert smtp.tls_context.check_hostname is True


async def test_the_sender_turns_connection_errors_into_email_send_error(
    fake_smtp: type[FakeSMTP],
) -> None:
    fake_smtp.fail_on_connect = True

    with pytest.raises(email_module.EmailSendError):
        await send_email("to@example.com", "Hello", "Body")
