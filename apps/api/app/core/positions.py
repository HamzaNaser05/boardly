"""Where a list or a card goes (fractional ordering, ADR 0006).

Positions are numbers. A new item gets the highest position plus a step, and an item dropped
between two others gets the number in the middle, so a move changes one row. The server
calculates positions: a client never sends one.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.core.errors import ConflictError

# The gap between two items added one after the other: 1024, 2048, 3072... A big gap leaves
# room to drop an item between two others many times before positions get very close.
POSITION_STEP = Decimal(1024)

# When two neighbours are closer than this, there is no good room between them: the items are
# numbered again (1024, 2048, 3072...). It takes about 20 drops into the same place to get
# here. We stop long before Python's Decimal starts rounding (after 28 digits), because then
# the "middle" could be equal to one of the neighbours.
MIN_POSITION_GAP = Decimal("0.001")


def position_after(last_position: Decimal | None) -> Decimal:
    """The position for a new item at the end. last_position is None when there are no items."""
    if last_position is None:
        return POSITION_STEP
    return last_position + POSITION_STEP


def position_between(before: Decimal | None, after: Decimal | None) -> Decimal:
    """The position between two neighbours. None means there is no neighbour on that side."""
    if after is None:
        return position_after(before)
    if before is None:
        # The first place. This can go below zero, which is fine: only the order matters.
        return after - POSITION_STEP
    return (before + after) / 2


@dataclass
class Placement:
    """The result of place_after."""

    # The position for the item that moves.
    position: Decimal
    # New positions for the other items, by ID. Empty unless they had to be numbered again.
    renumbered: dict[uuid.UUID, Decimal]


def place_after(
    siblings: Sequence[tuple[uuid.UUID, Decimal]], after_id: uuid.UUID | None
) -> Placement:
    """Choose the position for an item that goes right after `after_id` (None = first).

    `siblings` are the (id, position) of the other items, in order, without the item that
    moves. If `after_id` is not one of them, the client was looking at an old order: 409.
    """
    ids = [item_id for item_id, _ in siblings]
    positions = [position for _, position in siblings]

    if after_id is None:
        index = 0
    elif after_id in ids:
        index = ids.index(after_id) + 1
    else:
        raise ConflictError("The order has changed. Reload the board and try again.")

    # The moved item goes between siblings[index - 1] and siblings[index].
    has_both_neighbours = 0 < index < len(siblings)
    renumbered: dict[uuid.UUID, Decimal] = {}
    if has_both_neighbours and positions[index] - positions[index - 1] < MIN_POSITION_GAP:
        positions = [POSITION_STEP * number for number in range(1, len(siblings) + 1)]
        renumbered = dict(zip(ids, positions, strict=True))

    before = positions[index - 1] if index > 0 else None
    after = positions[index] if index < len(siblings) else None
    return Placement(position=position_between(before, after), renumbered=renumbered)
