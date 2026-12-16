# ADR 0010: Email verification flag on users, tokens in Redis

- Status: Accepted
- Date: 2026-12-14

## Context

The mentor requires verified accounts before a user can join boards or invite people, stored as a flag on the user.

## Decision

Add `users.is_verified` and `users.verified_at`. The Settings page sends a single-use link; only the SHA-256 hash of its token is stored, as a Redis key that expires after 24 hours. Using the link deletes the key, so it works once.

## Consequences

No extra table for short-lived tokens. If Redis is flushed, pending links stop working and the user requests a new one.
