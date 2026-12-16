# ADR 0006: Fractional positions for lists and cards

- Status: Accepted
- Date: 2026-12-14

## Context

Drag-and-drop changes the order of cards. Storing 1, 2, 3 means renumbering, saving and broadcasting many rows on every move.

## Decision

Store `position` as a number. A moved card gets a value between its new neighbours (between 1000 and 2000 gives 1500). The server calculates it from the neighbour IDs; the client never sends a position. When gaps get too small, renumber that one list.

## Consequences

A move updates one row and sends one event. Occasional renumbering is needed.
