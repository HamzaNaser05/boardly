# ADR 0011: Run locally with Docker Compose first, deploy to AWS later

- Status: Accepted
- Date: 2026-12-16

## Context

The first plan deployed every milestone to AWS. Building the app and running it in the cloud at the same time adds cost and work before the features exist.

## Decision

For now Boardly runs only locally with Docker Compose: API, web, PostgreSQL, Redis and Mailpit. Emails go to Mailpit by default, or to real inboxes through Gmail when configured (ADR 0014), instead of AWS SES. The Vite dev server forwards `/api` to the API, so the browser sees one address and sends the refresh cookie. To show live events across containers (NFR-RT-02), Docker Compose runs 2 API containers.

AWS deployment is planned later, when Hamza decides to deploy. Requirements that need AWS are marked "(after AWS deployment)" in `requirements.md`.

## Consequences

No cloud cost or AWS setup while building features. Secrets stay in a git-ignored `.env` file, and gitleaks in CI checks that none are committed. The code must not depend on AWS-only services, so sending email goes through one small SMTP module whose server is chosen by settings (ADR 0014).
