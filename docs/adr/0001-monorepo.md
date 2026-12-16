# ADR 0001: Use a single repository for backend and frontend

- Status: Accepted
- Date: 2026-12-14

## Context

Boardly has a FastAPI backend and a React frontend, built by one developer. Many features change both sides at once.

## Decision

Keep both in one repository: `apps/api` and `apps/web`, with shared `docs/` and `.github/`. CI workflows use path filters so each app is only checked when it changes.

## Consequences

One link for reviewers, one history, and a feature can land in a single PR. The two apps still have separate tooling and can be deployed separately.
