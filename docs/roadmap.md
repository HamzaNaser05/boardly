# Roadmap

Current milestone: **M3 — Boards, lists, cards**. M0, M1 and M2 are done (tags `v0.1.0`, `v0.2.0` and `v0.3.0`).

Everything runs locally with Docker Compose. AWS deployment is not planned yet; it comes later, when Hamza asks (ADR 0011).

| Milestone | Goal | Status |
|---|---|---|
| M0 Foundation | Repo structure, docs, docker compose, empty backend and frontend, CI green, `/health/live` and `/health/ready`. Tag `v0.1.0`. | Done |
| M1 Auth & accounts | Sign-up, log-in, refresh rotation, log-out, email verification (Mailpit by default, Gmail when configured), settings (JSONB), protected routes. Tag `v0.2.0`. | Done |
| M2 Permissions | Permission tables, seed of permissions and built-in groups (incl. Auditor), Super Admin seed command, permission dependency, permission tests. Tag `v0.3.0`. | Done |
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

## M1 checklist (done)

The numbers are the squash-merged PRs on `main`.

1. ✅ Error format, request IDs and JSON logs (#13), named constants instead of magic numbers (#14), tests against a real PostgreSQL and Redis (#15).
2. ✅ Users table, first migration and users repository (#16).
3. ✅ Sign-up with argon2 password hashing (#17), FR-AUTH-01, FR-AUTH-02, NFR-SEC-01.
4. ✅ Log-in with JWT access tokens and `GET /users/me` (#18), FR-AUTH-03.
5. ✅ Refresh token rotation, theft detection and log-out (#19), FR-AUTH-05, NFR-SEC-02, NFR-SEC-03.
6. ✅ Email verification: single-use links, Mailpit by default (#20), FR-AUTH-07 to FR-AUTH-09, FR-AUTH-11, NFR-SEC-10.
7. ✅ User settings (JSONB) and display name endpoints (#21), FR-SET-01, FR-SET-03, FR-AUTH-12.
8. ✅ Frontend foundation: Tailwind, shadcn/ui and Inter (#22), router, API client and generated API types (#23), Vitest (#24).
9. ✅ Sign-up and log-in pages (#25).
10. ✅ Session kept after reload, silent token renewal, protected routes and log-out with a confirmation (#26), FR-AUTH-04 to FR-AUTH-06.
11. ✅ CI fails when the generated API types are out of date (#27), NFR-MNT-03.
12. ✅ Verify-email banner, Settings page with "Verify account" and the `/verify-email` page (#28), FR-AUTH-07 to FR-AUTH-09.
13. ✅ Profile and Preferences cards (display name, theme, time zone, date format, dashboard sort) with Save buttons and toasts (#29), FR-AUTH-12, FR-SET-02, FR-SET-04.
14. ✅ Skeleton placeholders for the Settings cards (#30), NFR-UX-03.
15. ✅ Tag `v0.2.0` on the commit that merges this checklist.

Left for later on purpose: rate limits on log-in and sign-up (NFR-SEC-04, M6), using the date format, time zone and sort order on screen (M3).

## M2 checklist (done)

The numbers are the squash-merged PRs on `main`.

1. ✅ Permission tables (`permissions`, `permission_groups`, `permission_group_permissions`, `user_group_assignments`) and their migration (#32), FR-ADM-06 groundwork.
2. ✅ Permission keys as a Python enum, the seven built-in groups defined in code, and an idempotent seed that runs at start-up and by hand; every new account gets the User group (#33), NFR-SEC-05 groundwork.
3. ✅ Command that creates the first Super Admin (#34), FR-ADM-01.
4. ✅ `get_user_permissions` with a Redis cache that is cleared when groups or group permissions change (#35), NFR-SEC-06.
5. ✅ `require_permission` and `require_board_permission` (401, 404, 403), and a test that runs every built-in group against every permission key (#36), NFR-SEC-05, FR-ADM-05.
6. ✅ Tag `v0.3.0` on the commit that merges this checklist.

Left for later on purpose, and what M3 and later must remember:
- The M3 migration that creates `boards` also adds the foreign key `user_group_assignments.board_id → boards.id` (`ON DELETE CASCADE`), and updates the test `test_board_id_has_no_foreign_key_until_the_boards_table_exists`.
- Every service that changes who has a group, or what a group may do, calls the matching clear function from `app/services/permissions.py` after its commit (M3 boards, M5 members, M6 admin pages).
- Every new endpoint uses `require_permission` or `require_board_permission` and adds a test for each built-in group (Definition of Done).
- At least one Super Admin must always exist (FR-ADM-06): enforced in the M6 admin pages.
- The permission keys are not generated into frontend types yet: done when the first screen needs them.
