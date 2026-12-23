"""Business rules for cards (FR-CRD-01 to FR-CRD-08, FR-RT-01)."""

import uuid
from typing import Any

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.events import ActivityEvent
from app.core.positions import place_after, position_after
from app.models.card import Card
from app.models.user import User
from app.repositories import card_assignees as card_assignees_repo
from app.repositories import cards as cards_repo
from app.repositories.permissions import is_board_member
from app.schemas.card import CardCreate, CardMove, CardRead, CardUpdate
from app.services.activity import log_activity
from app.services.boards import get_board
from app.services.events import publish_event
from app.services.lists import get_list


async def create_card(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    board_id: uuid.UUID,
    list_id: uuid.UUID,
    data: CardCreate,
) -> Card:
    """Add a card at the end of a list (FR-CRD-01).

    The server chooses the position and the board: a client never does. The permission check
    has already run, but only for the board in the URL.
    """
    # 404 if the list does not exist or belongs to another board.
    list_ = await get_list(session, board_id, list_id)

    last_position = await cards_repo.get_last_position(session, list_.id)
    card = await cards_repo.add_card(
        session,
        list_id=list_.id,
        # Copied from the list, so the card and its list always agree (the database checks too).
        board_id=list_.board_id,
        title=data.title,
        position=position_after(last_position),
    )
    payload = {"card": CardRead.model_validate(card)}
    await log_activity(
        session, ActivityEvent.CARD_CREATED, board_id=board_id, actor_id=actor.id, payload=payload
    )
    await session.commit()
    await publish_event(
        redis, ActivityEvent.CARD_CREATED, board_id=board_id, actor_id=actor.id, payload=payload
    )
    return card


async def get_cards(session: AsyncSession, board_id: uuid.UUID) -> list[Card]:
    """All the cards of a board, in order. The board must exist (404 otherwise)."""
    await get_board(session, board_id)
    return await cards_repo.get_cards(session, board_id)


async def get_card(
    session: AsyncSession, board_id: uuid.UUID, card_id: uuid.UUID, *, reload: bool = False
) -> Card:
    """Return the card, or answer 404 (FR-CRD-03).

    The same answer for a card that does not exist and for a card of another board.
    """
    card = await cards_repo.get_card(session, board_id, card_id, reload=reload)
    if card is None:
        raise NotFoundError("Card not found.")
    return card


async def update_card(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    data: CardUpdate,
) -> Card:
    """Change the title, description and/or due date of a card (FR-CRD-04, FR-CRD-05).

    The client sends the version it saw. If the card has changed since, nothing is saved and
    the answer is 409 (FR-CRD-08).
    """
    # 404 first, so a missing card is not mistaken for a stale version.
    await get_card(session, board_id, card_id)

    # Only the fields the client sent. null means "clear it" for the description and the due date.
    values: dict[str, Any] = {}
    if "title" in data.model_fields_set:
        values["title"] = data.title
    if "description" in data.model_fields_set:
        # An empty description (only spaces) means "no description".
        values["description"] = data.description or None
    if "due_date" in data.model_fields_set:
        values["due_date"] = data.due_date

    card = await save_card(session, board_id, card_id, data.version, values)
    payload = {"card_id": card_id, "version": card.version, "changes": values}
    await log_activity(
        session, ActivityEvent.CARD_UPDATED, board_id=board_id, actor_id=actor.id, payload=payload
    )
    await session.commit()
    await publish_event(
        redis, ActivityEvent.CARD_UPDATED, board_id=board_id, actor_id=actor.id, payload=payload
    )
    return card


async def move_card(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    data: CardMove,
) -> Card:
    """Put a card right after another card, or first, in any list of the board (FR-RT-01).

    A move is an update like any other: a stale version gets 409 and moves nothing.
    """
    # 404 first, so a missing card is not mistaken for a stale version.
    card = await get_card(session, board_id, card_id)
    # Read it now: saving the move changes the same object.
    from_list_id = card.list_id
    # Lock the list the card goes to. Without this, two moves at the same moment could read
    # the same neighbours and choose the same position. 404 if it belongs to another board.
    list_ = await get_list(session, board_id, data.list_id, for_update=True)

    others = await cards_repo.get_other_positions(session, list_.id, card_id)
    placement = place_after(others, data.after_card_id)
    if placement.renumbered:
        await cards_repo.save_positions(session, list_.id, placement.renumbered)

    values = {"list_id": list_.id, "position": placement.position}
    card = await save_card(session, board_id, card_id, data.version, values)
    payload = {
        "card_id": card_id,
        "from_list_id": from_list_id,
        "to_list_id": list_.id,
        "after_card_id": data.after_card_id,
        "version": card.version,
    }
    await log_activity(
        session, ActivityEvent.CARD_MOVED, board_id=board_id, actor_id=actor.id, payload=payload
    )
    await session.commit()
    await publish_event(
        redis, ActivityEvent.CARD_MOVED, board_id=board_id, actor_id=actor.id, payload=payload
    )
    return card


async def save_card(
    session: AsyncSession,
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    version: int,
    values: dict[str, Any],
) -> Card:
    """Write the new values if the card still has this version, or answer 409 (FR-CRD-08).

    It does not commit: the caller does.
    """
    card = await cards_repo.update_card_if_version_matches(
        session, board_id=board_id, card_id=card_id, version=version, values=values
    )
    if card is None:
        # Someone saved first (or deleted the card a moment ago: then this is a 404).
        current = await get_card(session, board_id, card_id, reload=True)
        raise ConflictError(
            "The card was changed by someone else. Reload it and try again.",
            details={"current_version": current.version},
        )
    return card


async def delete_card(
    session: AsyncSession, redis: Redis, actor: User, board_id: uuid.UUID, card_id: uuid.UUID
) -> None:
    """Delete a card (FR-CRD-07).

    The database deletes its assignments and its comments with it.
    """
    card = await get_card(session, board_id, card_id)
    await cards_repo.delete_card(session, card)
    await log_activity(
        session,
        ActivityEvent.CARD_DELETED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"card_id": card_id, "title": card.title},
    )
    await session.commit()
    await publish_event(
        redis,
        ActivityEvent.CARD_DELETED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"card_id": card_id},
    )


async def assign_user(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Card:
    """Assign a board member to a card (FR-CRD-06). Doing it twice changes nothing.

    The card's version stays the same: adding a person cannot overwrite somebody's edit.
    """
    card = await get_card(session, board_id, card_id)
    # The same answer for a user who does not exist, so nobody can use this to find accounts.
    # keep=True: they cannot be removed from the board before the assignment is saved.
    if not await is_board_member(session, user_id=user_id, board_id=board_id, keep=True):
        raise NotFoundError("This user is not a member of the board.")

    await card_assignees_repo.add_assignee(session, card_id=card.id, user_id=user_id)
    await log_activity(
        session,
        ActivityEvent.CARD_UPDATED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"card_id": card_id, "assigned_user_id": user_id},
    )
    await session.commit()
    return await publish_assignees(session, redis, actor, board_id, card_id)


async def unassign_user(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    """Remove a user from a card (FR-CRD-06). Fine if they were not assigned.

    Membership is not checked: removing somebody who is no longer a member must work.
    """
    card = await get_card(session, board_id, card_id)
    await card_assignees_repo.remove_assignee(session, card_id=card.id, user_id=user_id)
    await log_activity(
        session,
        ActivityEvent.CARD_UPDATED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"card_id": card_id, "unassigned_user_id": user_id},
    )
    await session.commit()
    await publish_assignees(session, redis, actor, board_id, card_id)


async def publish_assignees(
    session: AsyncSession, redis: Redis, actor: User, board_id: uuid.UUID, card_id: uuid.UUID
) -> Card:
    """Tell everyone who is assigned to the card now, and return the card."""
    # The session still holds the card with its old assignees, so read it again.
    card = await get_card(session, board_id, card_id, reload=True)
    await publish_event(
        redis,
        ActivityEvent.CARD_UPDATED,
        board_id=board_id,
        actor_id=actor.id,
        payload={
            "card_id": card_id,
            "version": card.version,
            "changes": {"assignees": CardRead.model_validate(card).assignees},
        },
    )
    return card
