# Roadmap

All milestones up to the first release, **`v1.0.0`**, are done (tags `v0.1.0` to `v1.0.0`). What comes next is under "After v1.0.0".

Everything runs locally with Docker Compose. AWS deployment is not planned yet; it comes later, when Hamza asks (ADR 0011).

| Milestone | Goal | Status |
|---|---|---|
| M0 Foundation | Repo structure, docs, docker compose, empty backend and frontend, CI green, `/health/live` and `/health/ready`. Tag `v0.1.0`. | Done |
| M1 Auth & accounts | Sign-up, log-in, refresh rotation, log-out, email verification (Mailpit by default, Gmail when configured), settings (JSONB), protected routes. Tag `v0.2.0`. | Done |
| M2 Permissions | Permission tables, seed of permissions and built-in groups (incl. Auditor), Super Admin seed command, permission dependency, permission tests. Tag `v0.3.0`. | Done |
| M3 Boards, lists, cards | CRUD, dashboard, board view, card modal, version check on cards. Tag `v0.4.0`. | Done |
| M4 Drag-and-drop + live sync | Fractional positions, move endpoint, optimistic UI, WebSockets, Redis pub/sub, activity events enum. Tag `v0.5.0`. | Done |
| M5 Collaboration | Invitations by email (Mailpit by default, Gmail when configured), accept flow for verified users, member management, ownership transfer (FR-BRD-06), all member events live. Tag `v0.6.0`. | Done |
| M6 Comments, admin, caching | Comments, admin pages for groups, users and boards (FR-ADM-10, added on 23 Dec 2026), activity log + admin activity page, Redis caching and rate limits. Tag `v0.7.0`. | Done |
| M7 Release (local) | The whole app in Docker Compose with 2 API containers, docs pass, demo. Tag `v1.0.0`. | Done |
| After v1.0.0: tests and speed | 5 end-to-end tests with Playwright (NFR-MNT-06), a load test (NFR-PERF-02, NFR-PERF-03, NFR-RT-01) and Lighthouse (NFR-PERF-05, NFR-UX-01). Moved out of M7 on 23 Dec 2026. | Planned |
| Later: invite by name | Suggest people who already share a board with the user, without showing their email (FR-COL-11). There is no search over all accounts, on purpose: any user could look up who has an account. The pending invitations must show the name instead of the email, which needs a small data model change. After v1.0.0, if time allows. | Planned |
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

## M3 checklist (done)

The numbers are the squash-merged PRs on `main`.

1. ✅ Boards table and its migration, with the foreign key from `user_group_assignments.board_id` (#39), then the endpoints to create, list and read (#40) and to edit and delete boards (#41), FR-BRD-01 to FR-BRD-05.
2. ✅ Lists table and its migration (#42), then the endpoints to create and read (#43) and to rename and delete lists (#44), FR-LST-01 to FR-LST-03.
3. ✅ Cards table and its migration (#45), then the endpoints to create and read (#46) and to edit and delete cards, with the version check (#47), FR-CRD-01 to FR-CRD-05, FR-CRD-07, FR-CRD-08.
4. ✅ Card assignees (#48) and the endpoint that reads the board members (#49), FR-CRD-02, FR-CRD-06.
5. ✅ Dashboard with the create board dialog and the chosen sort order (#50), FR-BRD-01, FR-BRD-02, FR-SET-02.
6. ✅ Board page: read-only view with overdue cards marked (#51), add, rename and delete lists (#52), edit and delete the board (#53), FR-BRD-03 to FR-BRD-05, FR-LST-01 to FR-LST-03, FR-CRD-05.
7. ✅ Card window with its own URL (#54), editing the title, description and due date (#55), assigning people and deleting the card (#56), FR-CRD-01 to FR-CRD-08.
8. ✅ Tag `v0.4.0` on the commit that merges this checklist.

Left for later on purpose, and what M4 and later must remember:
- Reordering lists by drag-and-drop (FR-LST-04) is part of M4. List and card answers do not include `position`: the live events say what the moved item goes after instead.
- No board change publishes a live event yet. M4 adds the events to the existing board, list and card services too, not only to the new move endpoints.
- "Last activity" on the dashboard is the board's `updated_at` for now: it changes when the title or description is edited, not when a list or card changes.
- The board page makes four calls (board, lists, cards, members). NFR-PERF-04 asks for one call, served from Redis when cached: planned with the caching in M6.
- When a member is removed from a board, their rows in `card_assignees` for that board are deleted in the same transaction (M5, see `docs/data-model.md`).

## M4 checklist (done)

The numbers are the squash-merged PRs on `main`.

1. ✅ Endpoints to move cards and lists, with fractional positions calculated by the server (#59), FR-RT-03, FR-LST-04.
2. ✅ Drag cards within and between lists (#60) and drag lists (#61). The move shows at once, and goes back with a message if the API refuses it, FR-RT-01, FR-RT-02, FR-RT-06, FR-LST-04.
3. ✅ "Move" action in the card window, and a success toast for every change on a board (#62), FR-RT-10.
4. ✅ Activity events as a Python enum, and a live event published to Redis after every board, list and card change (#63), FR-RT-05.
5. ✅ WebSocket that sends the events of a board to everyone viewing it, with a ping and a new permission check every 25 seconds (#64), FR-RT-04, NFR-RT-03.
6. ✅ The board page updates live, reconnects by itself, and goes to the dashboard when the board is deleted (#65), FR-RT-04, FR-RT-08, FR-RT-09, NFR-RT-01.
7. ✅ Tag `v0.5.0` on the commit that merges this checklist.

Left for later on purpose, and what M5 and later must remember:
- Member changes (M5) and comments (M6) must publish their events too. The board page already loads everything again for an event it does not handle on its own; give each new event its own line in `useLiveBoard.ts` if that is too much.
- A member who loses access is disconnected at the next check, within about 25 seconds. M5 makes this immediate, and also handles a changed role (FR-RT-07).
- The events are only sent live, not saved. The `activity_log` table comes in M6.
- Live updates worked between two API processes on one computer. The official check with 2 API containers and 2 browsers is in M7 (NFR-RT-02).
- Not planned in a milestone (both "Could"): dragging with the keyboard (FR-RT-11; the "Move" action works with the keyboard) and showing who is viewing the board (FR-RT-12).

## M5 checklist (done)

The numbers are the squash-merged PRs on `main`.

1. ✅ Invitations table and its migration (#67), then the endpoints to send, list and revoke invitations, with a real email (#68), FR-COL-01 to FR-COL-04, FR-COL-06, FR-COL-07, FR-AUTH-10.
2. ✅ Endpoint to accept an invitation, only with a verified account that has the invited email (#69), FR-COL-04, FR-COL-05, FR-AUTH-10.
3. ✅ Endpoints to change roles, remove members and leave a board. A removed member is unassigned from the cards and disconnected at once (#70), FR-COL-08 to FR-COL-10, FR-RT-07.
4. ✅ When a Super Admin removes or demotes the Owner, the board passes to another member, or is deleted if nobody is left (#71), FR-BRD-06.
5. ✅ Members window: roles, removing and leaving, with buttons that change live with the user's role (#72), FR-COL-08 to FR-COL-10, FR-RT-07.
6. ✅ "Share" window: invite by email, and revoke or send again the pending invitations (#73), FR-COL-01, FR-COL-02, FR-COL-06, FR-COL-07.
7. ✅ Page that the invitation link opens: log in or sign up, verify, accept (#74), FR-COL-05, FR-AUTH-10. The same PR shows the hand cursor on every button and menu item.
8. ✅ Tag `v0.6.0` on the commit that merges this checklist.

Left for later on purpose, and what M6 and later must remember:
- Deleting an account (M6 admin pages) must pass on every board that the user owns: call `transfer_ownership` in `app/services/members.py` for each one, in the same transaction, and delete the board if it returns nobody (FR-BRD-06).
- There is no limit on how many invitations a user can send. It comes with the rate limits in M6.
- Sending and revoking an invitation publish no live event, because nothing on the board changes. Another Admin sees it the next time the list is loaded.
- After a log-in, only the invitation page brings people back. A link to a board or a card still leads to the dashboard. `return-to.ts` can be reused if this should change.
- Inviting someone by name (FR-COL-11, "Could") is planned after M7, if time allows.

## M6 checklist (done)

The numbers are the squash-merged PRs on `main`.

1. ✅ Comments: the table and its migration (#76), the endpoints with live events (#77), and the comments in the card window (#78), FR-CMT-01 to FR-CMT-04, FR-RT-04.
2. ✅ Search and sort on the dashboard (#79), FR-BRD-07 (new), FR-SET-02.
3. ✅ Every board change is saved in the activity log, in the same transaction as the change (#80), NFR-MNT-04, ADR 0012.
4. ✅ Endpoints for custom permission groups (#81), and for users: list them, give or take away groups (#82), rename, deactivate and activate (#83), and delete an account and pass on its boards (#84), FR-ADM-02 to FR-ADM-08, FR-BRD-06.
5. ✅ Admin area with the users page (#85, #86) and the groups page (#87, #88), FR-ADM-02 to FR-ADM-07.
6. ✅ Activity log: the endpoint (#89) and the page with filters (#90), FR-ADM-08, FR-ADM-09.
7. ✅ The logo and the page name in the browser tab (#91).
8. ✅ Boards page for admins: the endpoint (#92) and the page (#93), FR-ADM-10 (new).
9. ✅ See which users have a group (#94), FR-ADM-07.
10. ✅ A whole board in one call, with a copy in Redis (#95), used by the board page (#96), NFR-PERF-04, ADR 0016.
11. ✅ Rate limits for log-in, sign-up and invitations (#97), NFR-SEC-04, NFR-SEC-11 (new).
12. ✅ Tag `v0.7.0` on the commit that merges this checklist.

Left for later on purpose, and what M7 must remember:
- With the API in containers, the proxy in front of it has another address. Add it to `FORWARDED_ALLOW_IPS`, or all visitors share one rate limit counter (`docs/api.md`, "Rate limits").
- The E2E tests share one IP address too, so they get at most 5 sign-ups and 5 log-ins per minute.
- The rate limits and the copies of boards work without Redis, but the permission check does not: if Redis is down, requests that need a permission fail (ADR 0016).
- Not measured yet: the load test (NFR-PERF-02, NFR-PERF-03) and Lighthouse (NFR-PERF-05). k6 and Locust are not in the stack, so ask first.
- The activity log is never cleaned up, so it only grows.
- The activity page updates every 30 seconds, not live: the live events are for one board.

## M7 checklist (done)

The numbers are the squash-merged PRs on `main`.

1. ✅ The whole app starts with one command: nginx in front of 2 API containers, and a CI check that builds and starts it (#99), NFR-OPS-01, NFR-OPS-03, ADR 0017.
2. ✅ Live events between 2 API containers, checked by hand with 2 browsers (#99), NFR-RT-02.
3. ✅ Test coverage of the backend measured: 99% of the lines (the goal is 80%), NFR-MNT-05.
4. ✅ Docs compared with the real app, and a demo tour (`docs/demo.md`).
5. ✅ Tag `v1.0.0` on the commit that merges this checklist.

## After v1.0.0

**Version 1.0.1** is a small security fix, made after a security check on 23 Dec 2026 (libraries, secrets, code, container images, and attack attempts on a separate copy of the app):

- The API checks the mail server's certificate before it sends the password.
- A text or number that the database cannot store gets a 422, not a 500.
- Other websites cannot show Boardly inside their own page (`X-Frame-Options`).
- The web image installs the newest system packages when it is built.

Known and left open: a Content-Security-Policy, and warnings about system packages in the API image that have no fix yet.

On 23 Dec 2026 the plan of M7 changed: the features and the release came first, and these moved out of it. `docs/requirements.md` lists everything that is not built or not checked.

1. **End-to-end tests with Playwright** (NFR-MNT-06), five journeys: a new account, the first board, a live card move between two browsers, an invitation, and a Viewer who becomes an Editor. They should run against their own copy of the app, and empty the rate limit counters in its Redis, because all of them share one IP address.
2. **A load test** with 50 users (NFR-PERF-02, NFR-PERF-03), which also measures the live events (NFR-RT-01). Needs a new tool: Locust or k6.
3. **Lighthouse** for speed (NFR-PERF-05) and accessibility (NFR-UX-01).
4. Then the "Later" rows of the table above.
