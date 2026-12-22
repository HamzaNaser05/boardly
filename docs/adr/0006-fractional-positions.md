# ADR 0006: Fractional positions for lists and cards

- Status: Accepted
- Date: 2026-12-14

## Context

Drag-and-drop changes the order of cards. Storing 1, 2, 3 means renumbering, saving and broadcasting many rows on every move.

## Decision

Store `position` as a number. A moved card gets a value between its new neighbours (between 1000 and 2000 gives 1500). The server calculates it from the neighbour IDs; the client never sends a position. When gaps get too small, renumber that one list.

## Consequences

A move updates one row and sends one event. Occasional renumbering is needed.

## Details (added with the move endpoints, 2026-12-22)

- The client sends one neighbour ID: the item the moved one goes right after, or `null` for the first place. The server finds the other neighbour itself. With two IDs, a client with an old view could send two items that are no longer next to each other.
- "Too small" means a gap under 0.001. That is about 20 drops into the same place, and well before Python's `Decimal` starts rounding (28 digits).
- Moves that could choose the same position wait for each other: a card move locks the target list row, a list move locks the board row (`FOR NO KEY UPDATE`, so adding a row that points to the board, like an invitation, does not wait).
