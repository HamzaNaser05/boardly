# Roadmap

Current milestone: **M0 — Foundation** (repo cloned, no commits yet).

Everything runs locally with Docker Compose. AWS deployment is not planned yet; it comes later, when Hamza asks (ADR 0011).

| Milestone | Goal |
|---|---|
| M0 Foundation | Repo structure, docs, docker compose, empty backend and frontend, CI green, `/health/live` and `/health/ready`. Tag `v0.1.0`. |
| M1 Auth & accounts | Sign-up, log-in, refresh rotation, log-out, email verification (Mailpit by default, Gmail when configured), settings (JSONB), protected routes. |
| M2 Permissions | Permission tables, seed of permissions and built-in groups (incl. Auditor), Super Admin seed command, permission dependency, permission tests. |
| M3 Boards, lists, cards | CRUD, dashboard, board view, card modal. |
| M4 Drag-and-drop + live sync | Fractional positions, move endpoint, optimistic UI, WebSockets, Redis pub/sub, activity events enum, version check. |
| M5 Collaboration | Invitations by email (Mailpit by default, Gmail when configured), accept flow for verified users, member management, ownership transfer (FR-BRD-06), all member events live. |
| M6 Comments, admin, caching | Comments, admin pages for groups and users, activity log + admin activity page, Redis caching and rate limits. |
| M7 Release (local) | E2E tests, 2 API containers in Docker Compose, docs pass, demo rehearsal. Tag `v1.0.0`. |
| Later: AWS | Deployment to AWS (ECS, RDS, auto-scaling, budgets; email through Gmail, or SES with a domain). Planned only when Hamza asks. |

## M0 checklist

1. First commit on `main`: README, .gitignore (Python + Node), .editorconfig, CLAUDE.md, docs/.
2. GitHub setup (done by Hamza on github.com): protect `main`.
3. Folder structure: `apps/api`, `apps/web`, `.github/workflows`.
4. `docker-compose.yml` with postgres, redis, mailpit + `.env.example`.
5. Backend skeleton: uv project, FastAPI app, `/health/live` and `/health/ready`, pydantic-settings, ruff, mypy, pytest, Alembic initialised (no tables yet).
6. Frontend skeleton: Vite + React + TS strict, ESLint, Prettier, empty home page.
7. CI: `api-ci.yml` (lint, typecheck, tests), `web-ci.yml` (lint, typecheck, build) and gitleaks secret scanning.
8. PR template.
9. Tag `v0.1.0`.
