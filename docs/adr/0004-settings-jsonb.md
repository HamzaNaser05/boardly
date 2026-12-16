# ADR 0004: Store user settings in one JSONB column

- Status: Accepted
- Date: 2026-12-14

## Context

Users have preferences (theme, time zone, date format, dashboard sort) and more will be added. The mentor suggested a JSON field on the user.

## Decision

Add `users.settings` as JSONB with a default of `{}`, validated by a Pydantic schema with defaults, max 16 KB.

## Consequences

Adding a setting needs no migration. The database does not enforce the shape, so the API schema is the single place that does. JSONB is chosen over JSON because it is faster to read and can be indexed.
