## What changed

<!-- A short list of the changes. -->

## Why

<!-- The reason or problem this solves. -->

## Milestone and requirements

- Milestone: <!-- e.g. M1 -->
- Requirements: <!-- e.g. FR-AUTH-01, NFR-SEC-02, or "none" -->

## How to test

<!-- Steps a reviewer can follow, e.g. commands to run or pages to open. -->

## Checklist

<!-- Tick each line, or write "n/a" next to it if it does not apply. -->

- [ ] Tests added or updated, and passing
- [ ] Lint and type checks clean
- [ ] Alembic migration included and reviewed by hand (if a model changed)
- [ ] New endpoint: permission dependency + tests for each built-in group
- [ ] Board change: publishes the matching board event
- [ ] Docs updated (requirements, permissions, data model, ADR) if behaviour or design changed
- [ ] No secrets, `.env` values or personal data in the code
