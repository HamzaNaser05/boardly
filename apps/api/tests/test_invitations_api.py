"""Tests for sending, listing and revoking invitations (FR-COL-01 to FR-COL-07, FR-AUTH-10).

Every built-in group is tried on every endpoint, as the Definition of Done asks. No test sends
a real email: `send_email` is replaced by a fake that remembers what it was asked to send.
"""

import json
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_OWNER_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.core.config import get_settings
from app.core.email import EmailSendError
from app.core.logging_config import JsonFormatter
from app.core.tokens import hash_link_token
from app.models.board import Board
from app.models.invitation import Invitation, InvitationStatus
from app.models.user import User
from app.repositories import invitations as invitations_repo
from app.repositories.permissions import get_group_by_key
from app.services import invitations as invitations_service
from tests.test_boards_api import auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio

GUEST = "guest@example.com"

# Who may send, see and revoke invitations, written by hand from docs/permissions.md:
# (group, invitations as Editor or Viewer, invitations as Admin).
WHO_MAY_MANAGE = [
    (BOARD_OWNER_GROUP_KEY, True, True),
    (BOARD_ADMIN_GROUP_KEY, True, False),
    (BOARD_EDITOR_GROUP_KEY, False, False),
    (BOARD_VIEWER_GROUP_KEY, False, False),
    (SUPER_ADMIN_GROUP_KEY, True, True),
    (AUDITOR_GROUP_KEY, False, False),
]
SYSTEM_GROUPS = [SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY]


@dataclass
class SentEmail:
    to: str
    subject: str
    text: str
    html: str | None

    @property
    def token(self) -> str:
        match = re.search(r"/accept-invitation\?token=(\S+)", self.text)
        assert match is not None, "the email has no invitation link"
        return match.group(1)


@pytest.fixture(autouse=True)
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[SentEmail]:
    """Replaces the real sender in every test here: emails are collected instead of sent."""
    sent: list[SentEmail] = []

    async def fake_send_email(to: str, subject: str, text: str, html: str | None = None) -> None:
        sent.append(SentEmail(to, subject, text, html))

    monkeypatch.setattr(invitations_service, "send_email", fake_send_email)
    return sent


@pytest.fixture
def broken_mail_server(outbox: list[SentEmail], monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail(to: str, subject: str, text: str, html: str | None = None) -> None:
        raise EmailSendError("The mail server is down.")

    monkeypatch.setattr(invitations_service, "send_email", fail)


async def verified_user(
    session: AsyncSession, name: str, system_group: str | None = USER_GROUP_KEY
) -> User:
    user = await make_user(session, name, system_group=system_group)
    user.is_verified = True
    await session.flush()
    return user


@pytest.fixture
async def owner(db_session: AsyncSession) -> User:
    return await verified_user(db_session, "owner")


@pytest.fixture
async def board(db_session: AsyncSession, owner: User) -> Board:
    return await board_owned_by(db_session, owner)


async def person_with(session: AsyncSession, group_key: str, board: Board) -> User:
    """A verified user who has this built-in group: on the board, or system-wide."""
    if group_key in SYSTEM_GROUPS:
        return await verified_user(session, "person", system_group=group_key)
    person = await verified_user(session, "person")
    await give(session, person, group_key, board)
    return person


def url(board_id: uuid.UUID, invitation_id: uuid.UUID | str | None = None) -> str:
    base = f"/api/v1/boards/{board_id}/invitations"
    return base if invitation_id is None else f"{base}/{invitation_id}"


async def invite(
    client: AsyncClient, board: Board, actor: User, email: str = GUEST, role: str = "editor"
) -> Response:
    return await client.post(
        url(board.id), json={"email": email, "role": role}, headers=auth(actor)
    )


async def save_invitation(
    session: AsyncSession,
    board: Board,
    email: str = GUEST,
    group_key: str = BOARD_EDITOR_GROUP_KEY,
    sent_at: datetime | None = None,
) -> Invitation:
    """Put an invitation in the database without the API, e.g. one sent long ago."""
    group = await get_group_by_key(session, group_key)
    assert group is not None
    sent_at = sent_at or datetime.now(UTC)
    return await invitations_repo.create_invitation(
        session,
        board_id=board.id,
        invited_by=board.owner_id,
        email=email,
        group_id=group.id,
        token_hash=uuid.uuid4().hex,
        sent_at=sent_at,
        expires_at=sent_at + timedelta(days=7),
    )


async def count_invitations(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(Invitation)) or 0


# --- Sending ---


async def test_the_owner_invites_someone_and_they_get_an_email(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    outbox: list[SentEmail],
) -> None:
    response = await invite(client, board, owner)

    assert response.status_code == 201
    body = response.json()
    saved = await db_session.scalar(select(Invitation))
    assert saved is not None
    assert body == {
        "id": str(saved.id),
        "email": GUEST,
        "role": "editor",
        "invited_by_name": "owner",
        "sent_at": body["sent_at"],
        "expires_at": body["expires_at"],
        "is_expired": False,
    }
    group = await get_group_by_key(db_session, BOARD_EDITOR_GROUP_KEY)
    assert group is not None
    assert (saved.board_id, saved.invited_by, saved.group_id) == (board.id, owner.id, group.id)
    assert saved.status is InvitationStatus.PENDING
    # FR-COL-04: the link works for 7 days.
    assert saved.expires_at - saved.sent_at == timedelta(days=7)

    [email] = outbox
    assert email.to == GUEST
    assert email.html is not None
    assert (
        f'href="{get_settings().frontend_url}/accept-invitation?token={email.token}"' in email.html
    )
    for expected in ("owner", GUEST, "Roadmap", "Editor", "valid for 7 days"):
        assert expected in email.text


async def test_only_the_hash_of_the_token_is_kept(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    outbox: list[SentEmail],
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG):
        response = await invite(client, board, owner)
        listed = await client.get(url(board.id), headers=auth(owner))

    token = outbox[0].token
    saved = await db_session.scalar(select(Invitation))
    assert saved is not None
    # Even the person who invites cannot see the link: only the owner of the inbox can.
    assert saved.token_hash == hash_link_token(token)
    for place in (response.text, listed.text, caplog.text):
        assert token not in place
        assert saved.token_hash not in place


@pytest.mark.parametrize("role", ["admin", "editor", "viewer"])
@pytest.mark.parametrize(("group_key", "may_manage", "may_manage_admins"), WHO_MAY_MANAGE)
async def test_who_may_invite_and_as_what(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    outbox: list[SentEmail],
    group_key: str,
    may_manage: bool,
    may_manage_admins: bool,
    role: str,
) -> None:
    person = await person_with(db_session, group_key, board)
    allowed = may_manage_admins if role == "admin" else may_manage

    response = await invite(client, board, person, role=role)

    assert response.status_code == (201 if allowed else 403)
    assert len(outbox) == (1 if allowed else 0)
    if allowed:
        assert response.json()["role"] == role
    else:
        assert response.json()["error"]["code"] == "forbidden"
        assert await count_invitations(db_session) == 0


async def test_an_unverified_user_cannot_invite(
    client: AsyncClient, db_session: AsyncSession, outbox: list[SentEmail]
) -> None:
    unverified = await make_user(db_session, "new")
    board = await board_owned_by(db_session, unverified)

    response = await invite(client, board, unverified)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "email_not_verified"
    assert outbox == []


async def test_verification_is_checked_before_the_permission(
    client: AsyncClient, db_session: AsyncSession, board: Board
) -> None:
    # A stranger gets the same answer for a real board and a made-up one: nothing leaks.
    stranger = await make_user(db_session, "stranger")

    for board_id in (board.id, uuid.uuid4()):
        response = await client.post(
            url(board_id), json={"email": GUEST, "role": "editor"}, headers=auth(stranger)
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "email_not_verified"


@pytest.mark.parametrize(
    "body",
    [
        {"email": GUEST, "role": "owner"},
        {"email": GUEST, "role": "board_admin"},
        {"email": GUEST},
        {"email": "not-an-email", "role": "editor"},
        {"role": "editor"},
        {"email": GUEST, "role": "editor", "expires_at": "2099-01-01T00:00:00Z"},
    ],
)
async def test_invalid_input_is_refused(
    client: AsyncClient, board: Board, owner: User, outbox: list[SentEmail], body: dict[str, str]
) -> None:
    response = await client.post(url(board.id), json=body, headers=auth(owner))

    assert response.status_code == 422
    assert outbox == []


# --- Already a member, or already invited (FR-COL-06) ---


@pytest.mark.parametrize("email", ["member@example.com", "Member@Example.com"])
async def test_a_member_cannot_be_invited(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    outbox: list[SentEmail],
    email: str,
) -> None:
    member = await make_user(db_session, "member")
    await give(db_session, member, BOARD_VIEWER_GROUP_KEY, board)

    response = await invite(client, board, owner, email)

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "This person is already a member of this board."
    assert outbox == []


async def test_someone_with_an_account_who_is_not_a_member_can_be_invited(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    # A member of another board is not a member of this one.
    guest = await make_user(db_session, "guest")
    await board_owned_by(db_session, guest, "Their own board")

    assert (await invite(client, board, owner)).status_code == 201


@pytest.mark.parametrize("email", [GUEST, "Guest@Example.com"])
async def test_a_second_pending_invitation_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    outbox: list[SentEmail],
    email: str,
) -> None:
    await invite(client, board, owner)

    response = await invite(client, board, owner, email)

    assert response.status_code == 409
    assert response.json()["error"]["message"] == invitations_service.ALREADY_INVITED_MESSAGE
    assert len(outbox) == 1
    assert await count_invitations(db_session) == 1


async def test_two_requests_at_the_same_moment_get_the_same_answer(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    outbox: list[SentEmail],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The check finds nothing, as if the other request had not saved yet. The database rule
    # still stops the second invitation.
    await invite(client, board, owner)

    async def nothing_found(*_: object, **__: object) -> None:
        return None

    monkeypatch.setattr(invitations_repo, "get_pending_invitation", nothing_found)

    response = await invite(client, board, owner)

    assert response.status_code == 409
    assert response.json()["error"]["message"] == invitations_service.ALREADY_INVITED_MESSAGE
    assert len(outbox) == 1


async def test_someone_can_be_invited_again_after_the_invitation_expired(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    expired = await save_invitation(
        db_session, board, sent_at=datetime.now(UTC) - timedelta(days=8)
    )

    response = await invite(client, board, owner)

    assert response.status_code == 201
    await db_session.refresh(expired)
    assert expired.status is InvitationStatus.REVOKED


async def test_someone_can_be_invited_again_after_a_revoke(
    client: AsyncClient, board: Board, owner: User
) -> None:
    first = await invite(client, board, owner)
    await client.delete(url(board.id, first.json()["id"]), headers=auth(owner))

    assert (await invite(client, board, owner, role="viewer")).status_code == 201


# --- When the email cannot be sent ---


async def test_nothing_is_saved_if_the_email_cannot_be_sent(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    broken_mail_server: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    expired = await save_invitation(
        db_session, board, sent_at=datetime.now(UTC) - timedelta(days=8)
    )
    # Save what the test made, so the rollback only undoes what the request did.
    await db_session.commit()
    headers, invitations_url, board_id, owner_id = auth(owner), url(board.id), board.id, owner.id

    with caplog.at_level(logging.ERROR, logger=invitations_service.logger.name):
        response = await client.post(
            invitations_url, json={"email": GUEST, "role": "editor"}, headers=headers
        )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "email_unavailable"
    assert await count_invitations(db_session) == 1
    # The expired one was not closed either: the whole change was undone.
    await db_session.refresh(expired)
    assert expired.status is InvitationStatus.PENDING

    # We can find the failure in the logs, by ID. The invited email is not there.
    record = next(r for r in caplog.records if r.levelno == logging.ERROR)
    logged = json.loads(JsonFormatter().format(record))
    assert (logged["user_id"], logged["board_id"]) == (str(owner_id), str(board_id))
    assert GUEST not in caplog.text


# --- The limit of 20 in an hour (NFR-SEC-11) ---


async def test_a_user_can_send_twenty_invitations_in_an_hour(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    outbox: list[SentEmail],
) -> None:
    other_board = await board_owned_by(db_session, owner)
    admin = await person_with(db_session, BOARD_ADMIN_GROUP_KEY, board)
    for number in range(20):
        sent = await invite(client, board, owner, f"guest{number}@example.com")
        assert sent.status_code == 201
        # Refused before an email would be sent, so it is not counted.
        assert (await invite(client, board, owner, "guest0@example.com")).status_code == 409

    # The limit belongs to the user, so another board does not help.
    refused = await invite(client, other_board, owner)

    assert refused.status_code == 429
    assert refused.json()["error"]["message"] == (
        "Too many attempts. Please try again in 60 minutes."
    )
    assert len(outbox) == 20
    assert await count_invitations(db_session) == 20
    # Another person can still invite.
    assert (await invite(client, board, admin)).status_code == 201


# --- Listing (FR-COL-07) ---


@pytest.mark.parametrize(("group_key", "may_manage", "_"), WHO_MAY_MANAGE)
async def test_who_may_see_the_invitations(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    group_key: str,
    may_manage: bool,
    _: bool,
) -> None:
    await save_invitation(db_session, board)
    person = await person_with(db_session, group_key, board)

    response = await client.get(url(board.id), headers=auth(person))

    assert response.status_code == (200 if may_manage else 403)
    if may_manage:
        assert [item["email"] for item in response.json()] == [GUEST]


async def test_the_list_has_the_pending_ones_newest_first_and_marks_the_expired(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    now = datetime.now(UTC)
    await save_invitation(db_session, board, "old@example.com", sent_at=now - timedelta(days=8))
    await save_invitation(db_session, board, "new@example.com", BOARD_ADMIN_GROUP_KEY, sent_at=now)
    await save_invitation(db_session, board, "mid@example.com", sent_at=now - timedelta(days=6))
    # Not listed: closed ones, and those of another board.
    for status in (InvitationStatus.ACCEPTED, InvitationStatus.REVOKED):
        closed = await save_invitation(db_session, board, f"{status}@example.com")
        closed.status = status
        await db_session.flush()
    await save_invitation(db_session, await board_owned_by(db_session, owner, "Other"))

    response = await client.get(url(board.id), headers=auth(owner))

    assert [(i["email"], i["role"], i["is_expired"]) for i in response.json()] == [
        ("new@example.com", "admin", False),
        ("mid@example.com", "editor", False),
        ("old@example.com", "editor", True),
    ]


async def test_an_invitation_stays_in_the_list_when_its_sender_was_deleted(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    invitation = await save_invitation(db_session, board)
    invitation.invited_by = None
    await db_session.flush()

    response = await client.get(url(board.id), headers=auth(owner))

    assert [item["invited_by_name"] for item in response.json()] == [None]


# --- Revoking (FR-COL-07) ---


@pytest.mark.parametrize("offered", [BOARD_ADMIN_GROUP_KEY, BOARD_EDITOR_GROUP_KEY])
@pytest.mark.parametrize(("group_key", "may_manage", "may_manage_admins"), WHO_MAY_MANAGE)
async def test_who_may_revoke_which_invitation(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    group_key: str,
    may_manage: bool,
    may_manage_admins: bool,
    offered: str,
) -> None:
    invitation = await save_invitation(db_session, board, group_key=offered)
    person = await person_with(db_session, group_key, board)
    allowed = may_manage_admins if offered == BOARD_ADMIN_GROUP_KEY else may_manage

    response = await client.delete(url(board.id, invitation.id), headers=auth(person))

    assert response.status_code == (204 if allowed else 403)
    await db_session.refresh(invitation)
    assert invitation.status is (InvitationStatus.REVOKED if allowed else InvitationStatus.PENDING)
    assert (invitation.responded_at is not None) == allowed


async def test_an_expired_invitation_can_be_revoked_to_clean_up_the_list(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    expired = await save_invitation(
        db_session, board, sent_at=datetime.now(UTC) - timedelta(days=8)
    )

    response = await client.delete(url(board.id, expired.id), headers=auth(owner))

    assert response.status_code == 204
    assert (await client.get(url(board.id), headers=auth(owner))).json() == []


@pytest.mark.parametrize("status", [InvitationStatus.ACCEPTED, InvitationStatus.REVOKED])
async def test_a_closed_invitation_cannot_be_revoked(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    status: InvitationStatus,
) -> None:
    invitation = await save_invitation(db_session, board)
    invitation.status = status
    await db_session.flush()

    response = await client.delete(url(board.id, invitation.id), headers=auth(owner))

    assert response.status_code == 404
    await db_session.refresh(invitation)
    assert invitation.status is status


async def test_an_invitation_of_another_board_cannot_be_revoked(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    other_owner = await verified_user(db_session, "other")
    other_board = await board_owned_by(db_session, other_owner, "Other")
    invitation = await save_invitation(db_session, other_board)

    # The user may manage the board in the URL, but the invitation is not on it.
    response = await client.delete(url(board.id, invitation.id), headers=auth(owner))

    assert response.status_code == 404
    await db_session.refresh(invitation)
    assert invitation.status is InvitationStatus.PENDING


# --- Every endpoint: strangers, missing boards and missing tokens ---


async def call_all(client: AsyncClient, board_id: uuid.UUID, headers: dict[str, str]) -> set[int]:
    """The status codes of all three endpoints."""
    responses = [
        await client.post(url(board_id), json={"email": GUEST, "role": "editor"}, headers=headers),
        await client.get(url(board_id), headers=headers),
        await client.delete(url(board_id, uuid.uuid4()), headers=headers),
    ]
    return {response.status_code for response in responses}


async def test_a_stranger_gets_404(
    client: AsyncClient, db_session: AsyncSession, board: Board
) -> None:
    stranger = await verified_user(db_session, "stranger")

    assert await call_all(client, board.id, auth(stranger)) == {404}


async def test_a_board_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    admin = await verified_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    assert await call_all(client, uuid.uuid4(), auth(admin)) == {404}


async def test_every_endpoint_needs_a_token(client: AsyncClient, board: Board) -> None:
    assert await call_all(client, board.id, {}) == {401}
