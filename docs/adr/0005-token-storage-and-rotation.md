# ADR 0005: Access token in memory, refresh token in an httpOnly cookie with rotation

- Status: Accepted
- Date: 2026-12-14

## Context

The app needs JWT authentication. Tokens in localStorage can be read by any script injected through XSS.

## Decision

Access token: JWT, 15 minutes, kept in memory. Refresh token: 7 days, httpOnly + Secure + SameSite cookie, stored hashed in `refresh_tokens`, rotated on every use. Reusing a rotated token revokes all of the user's refresh tokens.

## Consequences

Page scripts cannot read the refresh token, and stolen tokens are detected. The frontend needs a refresh-and-retry step when a request returns 401.
