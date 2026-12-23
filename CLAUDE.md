# Boardly — project guide for Claude

Boardly is a Trello-style Kanban app (boards → lists → cards) where every change on a board appears live for everyone viewing it. It is Hamza's end-to-end internship capstone (Reconess), graded by a **code review** and a **live review**. The repo, its history and its docs are part of the grade.

## Read these before working on a feature

- `docs/requirements.md` — all functional (FR-*) and non-functional (NFR-*) requirements, with IDs and Must/Should/Could priorities. Reference the IDs in PRs and tests.
- `docs/data-model.md` — every table and field, plus the ERD.
- `docs/permissions.md` — how roles and permission checks work.
- `docs/api.md` — API conventions: error format and codes, request IDs, logs.
- `docs/adr/` — why the big decisions were made. Add a new ADR for any new major decision.

@docs/roadmap.md

## Working with Hamza

- Hamza is an intern and must be able to explain every line in the live review. Prefer clear, simple code over clever code. After each change, explain briefly what you did and why.
- Work in small steps: one change → one branch → one small PR. The project does not use GitHub issues or a project board; the roadmap is the plan.
- Ask before: adding a dependency that is not in the stack below, changing the data model or permissions design, or anything that is hard to undo.
- Never commit, push or open a PR unless Hamza asks.
- Hamza may write in Arabic or English. Reply in the language he uses. Code, comments, commit messages and docs are always in English.
- Plain language over jargon.

## Stack

| Area | Choice |
|---|---|
| Backend | Python 3.12+, FastAPI, uvicorn (server), Pydantic v2, SQLAlchemy 2.0 (async, asyncpg), Alembic, pydantic-settings, redis (Python client), argon2-cffi (password hashing), PyJWT (access tokens), email-validator (email format, used by Pydantic's `EmailStr`) |
| Data | PostgreSQL 16, Redis (cache, rate limits, pub/sub for live events, verification tokens) |
| Realtime | WebSockets in FastAPI + Redis pub/sub |
| Frontend | npm, Vite, React, TypeScript (strict; 6.0 until typescript-eslint supports 7), React Router, TanStack Query (server state), Zustand (client state), react-hook-form + zod, dnd-kit |
| UI kit | Tailwind v4 + shadcn/ui (Radix, lucide-react icons, sonner toasts, Inter font); see ADR 0015 and `docs/ui-kit.md` |
| Tooling | uv, ruff, mypy, pytest, httpx (test client); ESLint, Prettier, Vitest, MSW, Playwright; openapi-typescript (frontend types from the API's OpenAPI schema); gitleaks (secret scanning in CI) |
| Local dev | docker compose: postgres, redis, mailpit (catches emails locally); with `--profile app` also nginx and 2 API containers (ADR 0017). **This is the only target for now.** |
| Email | SMTP, chosen by `.env` (ADR 0014; `DOCKER_SMTP_HOST` for the API in Docker): Mailpit by default (tests, CI, fresh clones); Gmail with an App Password for real inboxes. Tests must never send real emails. |
| Release (local) | nginx in Docker: serves the built web app and shares the API calls between 2 API containers (ADR 0017) |
| Cloud | **Later, only when Hamza asks** (ADR 0011). Planned: AWS ECS Fargate, ECR, RDS, a hosted Redis, S3 + CloudFront, CloudWatch, email through Gmail (or SES with a domain); deploy with GitHub Actions using OIDC. Do not add AWS code or config until then. |

## Repository layout

```
apps/api/        FastAPI backend
apps/web/        React + TypeScript frontend
docs/            requirements, data model, permissions, roadmap, ADRs, images
.github/         workflows, PR template
docker-compose.yml
```

Backend layers inside `apps/api`: `routers/` (HTTP only) → `services/` (business rules, publish live events) → `repositories/` (all DB queries) → `models/` (SQLAlchemy) and `schemas/` (Pydantic). Routers never touch the database directly.

Frontend: one folder per feature under `src/features/` (auth, boards, board-view, comments, members, settings, admin, realtime), shared code in `src/components`, `src/lib`, `src/hooks`.

## Key design decisions (do not change without asking)

- **Permissions are RBAC with permission groups**, not a role column on board membership. Tables: `permissions`, `permission_groups` (scope `system` or `board`), `permission_group_permissions`, `user_group_assignments` (`board_id` null = system-wide). Every endpoint checks a permission key through a dependency, never a role name. See `docs/permissions.md`.
- **Built-in groups (all seeded):** system — Super Admin, Auditor (read-only), User; board — Owner, Admin, Editor, Viewer. Only the Owner or a Super Admin can delete a board or add/remove Admins. Only a Super Admin can remove the Owner. Admins cannot remove other Admins. Viewers are read-only. A Super Admin can do anything on any board.
- **Ownership:** stored in `boards.owner_id` and as an Owner assignment; only `transfer_ownership` changes it, both in one transaction. When the Owner is removed or deleted, it passes to the longest-standing Admin → Editor → Viewer; if nobody is left, the board is deleted.
- **Permission keys and activity events are Python enums**, defined once and generated into frontend types. Permissions are also seeded into the `permissions` table. Activity events = board events (sent live) + admin events (`group.*` and `user.*`, logged only), stored as the PostgreSQL enum `activity_event` in `activity_log` (`board_id` null for admin events).
- **Email verification:** `users.is_verified` flag. Unverified users cannot send or accept invitations. Verification tokens live in Redis for 24 hours; only the SHA-256 hash is stored, as the key.
- **Invitations:** offer Admin, Editor or Viewer only; one pending invitation per board + email (partial unique index); "expired" is not stored — a pending invitation past `expires_at` counts as expired.
- **User settings:** one JSONB column `users.settings`, validated by a Pydantic schema, with defaults.
- **Auth:** access JWT 15 min in memory; refresh token 7 days in an httpOnly cookie, rotated on every use, stored hashed in `refresh_tokens`; reuse of an old token revokes all the user's tokens.
- **Ordering:** lists and cards use fractional `position` values. The server calculates positions; never trust a position from the client.
- **Concurrency:** `cards.version` — a stale update returns HTTP 409.
- **Non-members get 404, not 403**, unless a system group lets them read. Members without the permission get 403. Admin pages give 403.
- **Due dates** are a `date` (no time). User text is plain text (no Markdown/HTML).
- **English only** — no language setting.
- **Dropped on purpose:** labels, notifications, board backgrounds, avatars.

## Conventions

- **Branches:** `<type>/<short-desc>`, types: `feat`, `fix`, `chore`, `docs`, `refactor`, `test`, `ci`, `infra`. Example: `feat/card-drag-drop`.
- **Commits:** Conventional Commits with a scope: `feat(api): ...`, `fix(web): ...`, scopes `api`, `web`, `infra`, `ci`, `docs`.
- **PRs:** squash merge into `main`; `main` is protected; PR description says what changed and why, the roadmap milestone (e.g. M1), and the requirement IDs it covers (e.g. FR-AUTH-01).
- **Naming:** Python `snake_case`, classes `PascalCase`; schemas `XCreate` / `XUpdate` / `XRead`; tables plural `snake_case`; URLs `/api/v1/...` plural nouns; React components `PascalCase.tsx`, hooks `useX.ts`; events `resource.action` (e.g. `card.moved`).
- **Errors:** one JSON shape everywhere: `{"error": {"code", "message", "details", "request_id"}}`. Services raise the classes in `app/core/errors.py`; codes are listed in `docs/api.md`.
- **Times:** stored in UTC (`timestamptz`). Due dates are the exception (`date`).

## Definition of done for any change

1. Tests added or updated, and passing.
2. Lint and type checks clean.
3. Alembic migration included if a model changed (and reviewed by hand).
4. New endpoint: permission dependency + tests for each built-in group.
5. Board change: publishes the matching board event.
6. Docs updated if behaviour or design changed (requirements, permissions, data model, ADR).

## Commands

Add the real commands here as they are created (e.g. `make test`, `make lint`, `make migrate`, `make seed`).

- `cp .env.example .env` — first-time setup
- `docker compose up -d` — start postgres, redis, mailpit
- `docker compose ps` — check they are running and healthy
- `docker compose down` — stop (add `-v` to also delete the data)
- Mailpit inbox: http://localhost:8025
- `docker compose --profile app up -d --build` — build and start the whole app on http://localhost:8080 (nginx + 2 API containers)
- `docker compose --profile app logs -f web` — see which API container answers each call
- `docker compose --profile app down` — stop the whole app

Backend (run inside `apps/api/`):

- `uv sync` — install the exact versions from `uv.lock`
- `uv run uvicorn app.main:app --reload` — start the API on http://localhost:8000 (docs at `/docs`)
- `uv run pytest` — tests (need `docker compose up -d`; they recreate the `boardly_test` database on every run and roll back each test; `TEST_DATABASE_URL` overrides the connection)
- `uv run ruff check .` and `uv run ruff format --check .` — lint and formatting
- `uv run mypy app tests migrations` — type checks
- `uv run alembic upgrade head` — apply migrations; `uv run alembic revision --autogenerate -m "..."` — new migration (then review it by hand; a migration never imports from `app/`)
- `uv run alembic check` — fails if a model changed without a migration (also run by the tests)
- `uv run python -m scripts.seed` — fill the permissions and the built-in groups (safe to repeat; the API also does it at start-up)
- `uv run python -m scripts.create_super_admin you@example.com` — create the first Super Admin (asks the password in the terminal), or give an existing account the Super Admin group

Frontend (run inside `apps/web/`):

- `npm ci` — install the exact versions from `package-lock.json`
- `npm run dev` — start the app on http://localhost:5173
- `npm run lint` — ESLint
- `npm run typecheck` — TypeScript
- `npm run format:check` — Prettier (`npm run format` fixes the formatting)
- `npm test` — Vitest unit tests (runs once)
- `npm run generate:api` — regenerate `src/lib/api-types.ts` from the API (no running API needed; CI fails if the committed file is out of date)
- `npm run build` — production build into `dist/`
