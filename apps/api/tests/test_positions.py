"""Tests for the position rules (ADR 0006). No database needed."""

import uuid
from decimal import Decimal

import pytest

from app.core.errors import ConflictError
from app.core.positions import MIN_POSITION_GAP, POSITION_STEP, place_after

A, B, C = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def test_the_first_item_gets_one_step() -> None:
    placement = place_after([], None)

    assert placement.position == POSITION_STEP
    assert placement.renumbered == {}


def test_between_two_items_is_the_middle() -> None:
    placement = place_after([(A, Decimal(1000)), (B, Decimal(2000))], A)

    assert placement.position == Decimal(1500)
    assert placement.renumbered == {}


def test_after_the_last_item_is_one_step_more() -> None:
    placement = place_after([(A, Decimal(1000)), (B, Decimal(2000))], B)

    assert placement.position == Decimal(2000) + POSITION_STEP


def test_before_the_first_item_is_one_step_less() -> None:
    placement = place_after([(A, Decimal(1000))], None)

    assert placement.position == Decimal(1000) - POSITION_STEP


def test_an_unknown_neighbour_is_a_conflict() -> None:
    with pytest.raises(ConflictError):
        place_after([(A, Decimal(1000))], uuid.uuid4())


def test_a_gap_of_exactly_the_minimum_is_still_used() -> None:
    placement = place_after([(A, Decimal(1)), (B, Decimal(1) + MIN_POSITION_GAP)], A)

    assert placement.renumbered == {}
    assert Decimal(1) < placement.position < Decimal(1) + MIN_POSITION_GAP


# The second case: two items with the same position, so there is no room at all.
@pytest.mark.parametrize("gap", [MIN_POSITION_GAP / 2, Decimal(0)])
def test_when_there_is_no_room_the_items_are_numbered_again(gap: Decimal) -> None:
    siblings = [(A, Decimal(5)), (B, Decimal(5) + gap), (C, Decimal(9))]

    placement = place_after(siblings, A)

    assert placement.renumbered == {
        A: POSITION_STEP,
        B: POSITION_STEP * 2,
        C: POSITION_STEP * 3,
    }
    assert placement.position == POSITION_STEP * Decimal("1.5")


def test_many_drops_into_the_same_place_always_find_room() -> None:
    # Always drop right after A, 200 times. Without numbering again, the Decimal would run
    # out of digits and two items would get the same position.
    siblings = [(A, POSITION_STEP), (B, POSITION_STEP * 2)]
    times_renumbered = 0

    for _ in range(200):
        placement = place_after(siblings, A)
        if placement.renumbered:
            times_renumbered += 1
            siblings = [(item_id, placement.renumbered[item_id]) for item_id, _ in siblings]
        siblings.insert(1, (uuid.uuid4(), placement.position))
        positions = [position for _, position in siblings]
        assert positions == sorted(set(positions))

    assert times_renumbered > 0
