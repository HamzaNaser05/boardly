# ADR 0008: Board events and permission keys as enums

- Status: Accepted
- Date: 2026-12-14

## Context

Event names and permission keys are used by the backend, the frontend and the database. Typos would break things silently. The mentor asked for events as an enum or key map.

## Decision

Define both once as Python enums. Generate them into frontend TypeScript types. Seed permission keys into the `permissions` table. The events enum holds board events (sent live) and admin events (`group.*`, logged only). Store it as the PostgreSQL enum `activity_event` in `activity_log` (see ADR 0012).

## Consequences

One source of truth; an unknown key fails validation. Adding an event or permission needs a code change and a migration.
