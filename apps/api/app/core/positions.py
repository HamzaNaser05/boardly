"""Where a new list or card goes when it is added at the end (fractional ordering).

Positions are numbers. A new item gets the highest position plus a step, so there is room to
drop an item between two others later (M4). The server calculates positions: a client never
sends one.
"""

from decimal import Decimal

# The gap between two items added one after the other: 1024, 2048, 3072... A big gap leaves
# room to drop an item between two others many times before positions get very close.
POSITION_STEP = Decimal(1024)


def position_after(last_position: Decimal | None) -> Decimal:
    """The position for a new item at the end. last_position is None when there are no items."""
    if last_position is None:
        return POSITION_STEP
    return last_position + POSITION_STEP
