# ADR 0009: Optimistic locking for cards with a version number

- Status: Accepted
- Date: 2026-12-14

## Context

Several people can edit the same card at the same time. Without a check, the last save silently overwrites the others.

## Decision

Add `cards.version`. Every update sends the version it read; if it no longer matches, the API returns 409 and the client shows the latest card.

## Consequences

No lost updates and no locks held. The frontend must handle 409.
