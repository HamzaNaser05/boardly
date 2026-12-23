# ADR 0017: The whole app in Docker Compose, with nginx in front of two API containers

- Status: Accepted
- Date: 2026-12-23

## Context

Someone with a fresh clone must be able to start everything with one command (NFR-OPS-01), and we must show that the API works with more than one container (NFR-OPS-03, NFR-RT-02). Until now Docker Compose only ran PostgreSQL, Redis and Mailpit.

The browser must still see one address, because of the refresh token cookie (NFR-SEC-02). While developing, the Vite dev server does this. It is made for writing code: it builds the files on request, and forwards to one address.

## Decision

- **nginx** serves the built pages and shares the calls to `/api` between the API containers. If one stops, it uses the other.
- **A Compose profile, `app`.** `docker compose up -d` still starts only the three services for developing. `docker compose --profile app up -d --build` starts everything, on http://localhost:8080.
- **A separate `migrate` container** updates the tables before the API starts, so two API containers never do it at the same moment.
- **The API containers have no port on the computer.** Only nginx reaches them, so they can believe the visitor's address that nginx sends. nginx replaces that header, so a visitor cannot invent an address (NFR-SEC-04).
- **`DOCKER_SMTP_HOST`** in `.env` says where the containers send emails: Mailpit has another address inside Docker than on the computer.

## Consequences

- One more tool to know, with one short config file: `apps/web/nginx.conf`.
- The log of nginx shows which API container answered. It leaves out the part of an address after "?", because the links in emails have a token there.
- Both ways of running use the same database, so the same accounts and boards.
- When an API container stops, its live connections close and the browsers connect again to the other one. A request at that moment can take about 2 seconds longer.
- For AWS, S3 with CloudFront and a load balancer are planned instead of nginx (ADR 0011). The API image can be used again.
