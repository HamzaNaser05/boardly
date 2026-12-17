# Roadmap

Current milestone: **M1 — Auth & accounts**. M0 is done (tag `v0.1.0`).

Everything runs locally with Docker Compose. AWS deployment is not planned yet; it comes later, when Hamza asks (ADR 0011).

| Milestone | Goal | Status |
|---|---|---|
| M0 Foundation | Repo structure, docs, docker compose, empty backend and frontend, CI green, `/health/live` and `/health/ready`. Tag `v0.1.0`. | Done |
| M1 Auth & accounts | Sign-up, log-in, refresh rotation, log-out, email verification (Mailpit by default, Gmail when configured), settings (JSONB), protected routes. | In progress |
| M2 Permissions | Permission tables, seed of permissions and built-in groups (incl. Auditor), Super Admin seed command, permission dependency, permission tests. | Planned |
| M3 Boards, lists, cards | CRUD, dashboard, board view, card modal. | Planned |
| M4 Drag-and-drop + live sync | Fractional positions, move endpoint, optimistic UI, WebSockets, Redis pub/sub, activity events enum, version check. | Planned |
| M5 Collaboration | Invitations by email (Mailpit by default, Gmail when configured), accept flow for verified users, member management, ownership transfer (FR-BRD-06), all member events live. | Planned |
| M6 Comments, admin, caching | Comments, admin pages for groups and users, activity log + admin activity page, Redis caching and rate limits. | Planned |
| M7 Release (local) | E2E tests, 2 API containers in Docker Compose, docs pass, demo rehearsal. Tag `v1.0.0`. | Planned |
| Later: AWS | Deployment to AWS (ECS, RDS, auto-scaling, budgets; email through Gmail, or SES with a domain). Planned only when Hamza asks. | Planned |

## M0 checklist (done)

1. ✅ First commit on `main`: README, .gitignore (Python + Node), .editorconfig, CLAUDE.md, docs/.
2. ✅ GitHub setup (done by Hamza on github.com): protect `main` (PRs only, squash merge). CI runs on every PR but is not a required check: Hamza makes sure it is green before merging. GitHub issues and a project board were skipped on purpose: the roadmap is the plan.
3. ✅ Folder structure: `apps/api`, `apps/web`, `.github/workflows`.
4. ✅ `docker-compose.yml` with postgres, redis, mailpit + `.env.example`.
5. ✅ Backend skeleton: uv project, FastAPI app, `/health/live` and `/health/ready`, pydantic-settings, ruff, mypy, pytest, Alembic initialised (no tables yet).
6. ✅ Frontend skeleton: Vite + React + TS strict, ESLint, Prettier, empty home page. TypeScript stays on 6.0 until typescript-eslint supports 7.
7. ✅ CI: `api-ci.yml` (lint, typecheck, tests), `web-ci.yml` (lint, typecheck, build) and gitleaks secret scanning.
8. ✅ PR template.
9. ✅ Tag `v0.1.0` on the commit that merges this checklist.
