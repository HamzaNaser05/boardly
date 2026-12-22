"""Tests for the invitations table and its queries: the rules the database itself guarantees
(docs/data-model.md, FR-COL-04, FR-COL-06, FR-BRD-04).
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import BOARD_EDITOR_GROUP_KEY
from app.models.board import Board
from app.models.invitation import Invitation, InvitationStatus
from app.models.permission_group import PermissionGroup
from app.models.user import User
from app.repositories import invitations as invitations_repo
from app.repositories.permissions import get_group_by_key
from tests.helpers import make_board
from tests.test_permission_tables import make_user, refused_by_database

pytestmark = pytest.mark.anyio

SENT_AT = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
EXPIRES_AT = SENT_AT + timedelta(days=7)
GUEST = "omar@example.com"
ONE_PENDING_RULE = "uq_invitations_board_id_email_pending"


@pytest.fixture
async def owner(db_session: AsyncSession) -> User:
    return await make_user(db_session, "owner@example.com")


@pytest.fixture
async def board(db_session: AsyncSession, owner: User) -> Board:
    return await make_board(db_session, owner)


async def invite(
    session: AsyncSession,
    board: Board,
    email: str = GUEST,
    *,
    invited_by: User | None = None,
    token_hash: str | None = None,
) -> Invitation:
    """Invite someone as an Editor, by default from the Owner of the board."""
    group = await get_group_by_key(session, BOARD_EDITOR_GROUP_KEY)
    assert group is not None
    return await invitations_repo.create_invitation(
        session,
        board_id=board.id,
        invited_by=invited_by.id if invited_by else board.owner_id,
        email=email,
        group_id=group.id,
        token_hash=token_hash or uuid.uuid4().hex,
        sent_at=SENT_AT,
        expires_at=EXPIRES_AT,
    )


async def count_invitations(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(Invitation)) or 0


async def test_a_new_invitation_is_pending(db_session: AsyncSession, board: Board) -> None:
    invitation = await invite(db_session, board)
    await db_session.refresh(invitation)

    assert invitation.id is not None
    assert invitation.status is InvitationStatus.PENDING
    assert (invitation.sent_at, invitation.expires_at) == (SENT_AT, EXPIRES_AT)
    assert (invitation.accepted_by, invitation.responded_at) == (None, None)


# --- One pending invitation per board and email ---


@pytest.mark.parametrize("email", [GUEST, "Omar@Example.com"])
async def test_a_second_pending_invitation_is_refused(
    db_session: AsyncSession, board: Board, email: str
) -> None:
    await invite(db_session, board)

    async with refused_by_database(db_session, ONE_PENDING_RULE):
        await invite(db_session, board, email)


@pytest.mark.parametrize("status", [InvitationStatus.ACCEPTED, InvitationStatus.REVOKED])
async def test_someone_can_be_invited_again_after_a_closed_invitation(
    db_session: AsyncSession, board: Board, status: InvitationStatus
) -> None:
    for _ in range(2):
        closed = await invite(db_session, board)
        closed.status = status
        await db_session.flush()

    new = await invite(db_session, board)

    assert await count_invitations(db_session) == 3
    found = await invitations_repo.get_pending_invitation(
        db_session, board_id=board.id, email=GUEST.upper()
    )
    assert found is new


async def test_other_people_and_other_boards_do_not_count(
    db_session: AsyncSession, board: Board, owner: User
) -> None:
    other_board = await make_board(db_session, owner, "Other")

    await invite(db_session, board)
    await invite(db_session, board, "sara@example.com")
    await invite(db_session, other_board)

    assert await count_invitations(db_session) == 3


async def test_two_invitations_cannot_share_a_token(db_session: AsyncSession, board: Board) -> None:
    await invite(db_session, board, token_hash="same")

    async with refused_by_database(db_session, "uq_invitations_token_hash"):
        await invite(db_session, board, "sara@example.com", token_hash="same")


# --- Expired invitations ---


async def test_an_expired_invitation_is_closed_to_make_room(
    db_session: AsyncSession, board: Board
) -> None:
    expired = await invite(db_session, board)

    # Exactly at expires_at it does not work any more.
    await invitations_repo.revoke_expired_invitation(
        db_session, board_id=board.id, email=GUEST.upper(), now=EXPIRES_AT
    )
    await invite(db_session, board)

    await db_session.refresh(expired)
    assert expired.status is InvitationStatus.REVOKED
    assert expired.responded_at == EXPIRES_AT


async def test_only_that_expired_invitation_is_closed(
    db_session: AsyncSession, board: Board, owner: User
) -> None:
    other_board = await make_board(db_session, owner, "Other")
    others = [
        await invite(db_session, board, "sara@example.com"),
        await invite(db_session, other_board),
    ]
    still_works = await invite(db_session, board)

    await invitations_repo.revoke_expired_invitation(
        db_session, board_id=board.id, email=GUEST, now=EXPIRES_AT - timedelta(seconds=1)
    )
    await db_session.refresh(still_works)
    assert still_works.status is InvitationStatus.PENDING

    await invitations_repo.revoke_expired_invitation(
        db_session, board_id=board.id, email=GUEST, now=EXPIRES_AT
    )
    for invitation in others:
        await db_session.refresh(invitation)
        assert invitation.status is InvitationStatus.PENDING


# --- Deleting a board, a user or a group ---


async def test_deleting_a_board_deletes_its_invitations_only(
    db_session: AsyncSession, board: Board, owner: User
) -> None:
    other = await invite(db_session, await make_board(db_session, owner, "Other"))
    await invite(db_session, board)

    await db_session.execute(delete(Board).where(Board.id == board.id))

    assert list(await db_session.scalars(select(Invitation.id))) == [other.id]


async def test_deleting_a_user_keeps_the_invitation(db_session: AsyncSession, board: Board) -> None:
    admin = await make_user(db_session, "admin@example.com")
    guest = await make_user(db_session, GUEST)
    invitation = await invite(db_session, board, invited_by=admin)
    invitation.status = InvitationStatus.ACCEPTED
    invitation.accepted_by = guest.id
    await db_session.flush()

    await db_session.execute(delete(User).where(User.id.in_([admin.id, guest.id])))

    await db_session.refresh(invitation)
    assert invitation.invited_by is None
    assert invitation.accepted_by is None
    assert invitation.email == GUEST


async def test_a_group_that_an_invitation_offers_cannot_be_deleted(
    db_session: AsyncSession, board: Board
) -> None:
    invitation = await invite(db_session, board)

    async with refused_by_database(db_session, "fk_invitations_group_id_permission_groups"):
        await db_session.execute(
            delete(PermissionGroup).where(PermissionGroup.id == invitation.group_id)
        )
