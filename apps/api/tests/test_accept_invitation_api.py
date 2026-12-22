"""Tests for accepting an invitation (FR-COL-04, FR-COL-05, FR-AUTH-10, NFR-SEC-10)."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.core.database import get_session_factory
from app.core.errors import InvalidTokenError
from app.core.redis import get_redis
from app.core.tokens import hash_link_token
from app.models.board import Board
from app.models.invitation import Invitation, InvitationStatus
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories.invitations import get_pending_invitation_by_token_for_update
from app.schemas.invitation import InvitationAccepted
from app.services import invitations as invitations_service
from app.services.events import board_channel
from tests.helpers import SavedBoard
from tests.test_boards_api import auth, board_owned_by, give, make_user
from tests.test_invitations_api import GUEST, save_invitation, url, verified_user

pytestmark = pytest.mark.anyio

ACCEPT_URL = "/api/v1/invitations/accept"
TOKEN = "the-token-from-the-email"

# Long enough for a second request to reach the row that the first one holds.
OVERLAP_SECONDS = 0.3


@pytest.fixture
async def owner(db_session: AsyncSession) -> User:
    return await verified_user(db_session, "owner")


@pytest.fixture
async def board(db_session: AsyncSession, owner: User) -> Board:
    return await board_owned_by(db_session, owner)


@pytest.fixture
async def guest(db_session: AsyncSession) -> User:
    """The invited person: a verified account with the invited email."""
    user = await verified_user(db_session, "guest")
    assert user.email == GUEST
    return user


async def invite_guest(
    session: AsyncSession,
    board: Board,
    group_key: str = BOARD_EDITOR_GROUP_KEY,
    *,
    email: str = GUEST,
    sent_at: datetime | None = None,
) -> Invitation:
    """A saved invitation whose link holds TOKEN."""
    invitation = await save_invitation(session, board, email, group_key, sent_at)
    invitation.token_hash = hash_link_token(TOKEN)
    await session.flush()
    return invitation


async def accept(client: AsyncClient, user: User, token: str = TOKEN) -> Response:
    return await client.post(ACCEPT_URL, json={"token": token}, headers=auth(user))


async def is_member(session: AsyncSession, user: User, board: Board) -> bool:
    found = await session.scalar(
        select(UserGroupAssignment.id).where(
            UserGroupAssignment.user_id == user.id, UserGroupAssignment.board_id == board.id
        )
    )
    return found is not None


# --- Joining ---


@pytest.mark.parametrize(
    ("group_key", "role", "can_add_a_list"),
    [
        (BOARD_ADMIN_GROUP_KEY, "admin", True),
        (BOARD_EDITOR_GROUP_KEY, "editor", True),
        (BOARD_VIEWER_GROUP_KEY, "viewer", False),
    ],
)
async def test_the_guest_joins_with_the_offered_role_and_can_open_the_board_at_once(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    guest: User,
    group_key: str,
    role: str,
    can_add_a_list: bool,
) -> None:
    invitation = await invite_guest(db_session, board, group_key)
    board_url = f"/api/v1/boards/{board.id}"
    # This also saves "no permissions here" in Redis: accepting must clear it.
    assert (await client.get(board_url, headers=auth(guest))).status_code == 404

    response = await accept(client, guest)

    assert response.status_code == 200
    assert response.json() == {"board_id": str(board.id), "role": role}
    assert (await client.get(board_url, headers=auth(guest))).status_code == 200
    added = await client.post(f"{board_url}/lists", json={"title": "New"}, headers=auth(guest))
    assert added.status_code == (201 if can_add_a_list else 403)
    members = await client.get(f"{board_url}/members", headers=auth(owner))
    assert {"id": str(guest.id), "display_name": "guest", "role": role} in members.json()

    await db_session.refresh(invitation)
    assert invitation.status is InvitationStatus.ACCEPTED
    assert invitation.accepted_by == guest.id
    assert invitation.responded_at is not None
    assignment = await db_session.scalar(
        select(UserGroupAssignment).where(
            UserGroupAssignment.user_id == guest.id, UserGroupAssignment.board_id == board.id
        )
    )
    assert assignment is not None
    # We keep who let them in: the person who sent the invitation.
    assert assignment.granted_by == owner.id


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_every_system_group_can_accept_its_own_invitation(
    client: AsyncClient, db_session: AsyncSession, board: Board, system_group: str
) -> None:
    person = await verified_user(db_session, "person", system_group=system_group)
    await invite_guest(db_session, board, email=person.email)

    assert (await accept(client, person)).status_code == 200
    assert await is_member(db_session, person, board)


async def test_upper_and_lower_case_in_the_email_do_not_matter(
    client: AsyncClient, db_session: AsyncSession, board: Board, guest: User
) -> None:
    await invite_guest(db_session, board, email="Guest@Example.COM")

    assert (await accept(client, guest)).status_code == 200


async def test_the_invitation_still_works_after_its_sender_was_deleted(
    client: AsyncClient, db_session: AsyncSession, board: Board, guest: User
) -> None:
    invitation = await invite_guest(db_session, board)
    invitation.invited_by = None
    await db_session.flush()

    assert (await accept(client, guest)).status_code == 200


async def test_the_open_boards_are_told_who_joined_without_the_email(
    client: AsyncClient, db_session: AsyncSession, board: Board, guest: User
) -> None:
    await invite_guest(db_session, board, BOARD_VIEWER_GROUP_KEY)
    async with get_redis().pubsub() as pubsub:
        await pubsub.subscribe(board_channel(board.id))
        # The first message only says that we are listening.
        assert await pubsub.get_message(timeout=5) is not None

        await accept(client, guest)

        message = await pubsub.get_message(timeout=5)
    assert message is not None
    event = json.loads(message["data"])
    assert (event["event"], event["actor_id"]) == ("member.added", str(guest.id))
    # The whole payload, so there is no email in it.
    assert event["payload"] == {
        "member": {"id": str(guest.id), "display_name": "guest", "role": "viewer"}
    }


# --- Links that do not work (FR-COL-04) ---


async def test_a_link_works_only_once(
    client: AsyncClient, db_session: AsyncSession, board: Board, guest: User
) -> None:
    await invite_guest(db_session, board)
    await accept(client, guest)

    response = await accept(client, guest)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_token"


async def test_wrong_revoked_and_expired_links_get_the_same_answer(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User, guest: User
) -> None:
    answers = [await accept(client, guest, "wrong-token")]

    revoked = await invite_guest(db_session, board)
    await client.delete(url(board.id, revoked.id), headers=auth(owner))
    answers.append(await accept(client, guest))

    revoked.token_hash = "other"
    await db_session.flush()
    just_expired = datetime.now(UTC) - timedelta(days=7)
    await invite_guest(db_session, board, sent_at=just_expired)
    answers.append(await accept(client, guest))

    for answer in answers:
        assert answer.status_code == 400
        error = answer.json()["error"]
        assert (error["code"], error["message"]) == (
            "invalid_token",
            invitations_service.INVALID_LINK_MESSAGE,
        )
    assert not await is_member(db_session, guest, board)


# --- Refusals that keep the link working (FR-COL-05) ---


async def test_an_unverified_user_can_accept_after_verifying(
    client: AsyncClient, db_session: AsyncSession, board: Board
) -> None:
    newcomer = await make_user(db_session, "guest")
    await invite_guest(db_session, board)

    refused = await accept(client, newcomer)

    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "email_not_verified"
    assert not await is_member(db_session, newcomer, board)

    newcomer.is_verified = True
    await db_session.flush()
    assert (await accept(client, newcomer)).status_code == 200


async def test_a_forwarded_link_does_not_let_someone_else_in(
    client: AsyncClient, db_session: AsyncSession, board: Board, guest: User
) -> None:
    await invite_guest(db_session, board)
    someone_else = await verified_user(db_session, "else")

    refused = await accept(client, someone_else)

    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "wrong_account"
    # They do not learn which email was invited.
    assert GUEST not in refused.text
    assert not await is_member(db_session, someone_else, board)
    # The invited person can still use it.
    assert (await accept(client, guest)).status_code == 200


async def test_a_member_keeps_their_role(
    client: AsyncClient, db_session: AsyncSession, board: Board, guest: User
) -> None:
    await give(db_session, guest, BOARD_VIEWER_GROUP_KEY, board)
    invitation = await invite_guest(db_session, board, BOARD_ADMIN_GROUP_KEY)

    response = await accept(client, guest)

    assert response.status_code == 409
    await db_session.refresh(invitation)
    assert invitation.status is InvitationStatus.PENDING


async def test_accepting_needs_a_log_in(client: AsyncClient) -> None:
    assert (await client.post(ACCEPT_URL, json={"token": TOKEN})).status_code == 401


@pytest.mark.parametrize("body", [{}, {"token": ""}, {"token": "x" * 201}])
async def test_a_missing_or_absurd_token_is_refused(
    client: AsyncClient, guest: User, body: dict[str, str]
) -> None:
    response = await client.post(ACCEPT_URL, json=body, headers=auth(guest))

    assert response.status_code == 422


async def test_the_token_never_appears_in_the_logs(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    guest: User,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await invite_guest(db_session, board)

    with caplog.at_level(logging.DEBUG, logger="app"):
        await accept(client, guest)

    assert TOKEN not in caplog.text


# --- At the same moment (real, separate connections: see saved_board) ---


@pytest.fixture
async def saved_guest(saved_board: SavedBoard, clean_redis: None) -> AsyncIterator[User]:
    """A really committed guest, invited to saved_board. Deleted after the test."""
    factory = get_session_factory()
    async with factory() as session:
        guest = await verified_user(session, "guest")
        board = await session.get(Board, saved_board.board_id)
        assert board is not None
        await invite_guest(session, board)
        await session.commit()
    try:
        yield guest
    finally:
        async with factory() as session:
            await session.execute(delete(User).where(User.id == guest.id))
            await session.commit()


async def test_a_second_accept_waits_for_the_first_and_is_then_refused(saved_guest: User) -> None:
    factory = get_session_factory()

    async def accept_again() -> InvitationAccepted:
        async with factory() as session:
            return await invitations_service.accept_invitation(
                session, get_redis(), saved_guest, TOKEN
            )

    async with factory() as first:
        # The first request is halfway: it has closed the invitation but not committed yet.
        found = await get_pending_invitation_by_token_for_update(first, hash_link_token(TOKEN))
        assert found is not None
        found[0].status = InvitationStatus.ACCEPTED
        await first.flush()

        second = asyncio.create_task(accept_again())
        await asyncio.sleep(OVERLAP_SECONDS)
        assert not second.done()

        await first.commit()

    # Without the lock, the second would have read "pending" and let the user in as well.
    with pytest.raises(InvalidTokenError):
        await second
