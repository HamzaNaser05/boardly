# Boardly — Functional and Non-Functional Requirements

Author: Hamza Nasser · Last updated: Dec 23, 2026 · Source of truth: this file (exported from the Claude Doc)

## Overview and scope

Boardly is a Trello-style Kanban app where a team shares boards, lists and cards, and every member sees changes, including card moves, live without refreshing.

It is the end-to-end capstone for my Reconess internship. It is graded through a code review and a live review.

**Stack:** FastAPI (Python), PostgreSQL with SQLAlchemy and Alembic, Redis, React with TypeScript. It runs locally with Docker Compose; deployment to AWS comes later (ADR 0011).

**Priority labels** (MoSCoW):

- **Must:** required by the capstone spec; the project fails review without it.
- **Should:** expected for a production-quality result; planned in the main milestones.
- **Could:** stretch goals, built only if time allows.

## Users, roles and permissions

Access works on two levels. **System roles** decide what a user can do anywhere in the app, and **board roles** decide what a member can do on one board. Both kinds of role are permission groups.

- A **permission** is one action, such as `card.create` or `board.delete`.
- A **permission group** is a named set of permissions. Each group has a scope: `system` or `board`.
- A **group assignment** gives a user a group. A system assignment has no board. A board assignment names the board, and a user has at most one group per board.
- To check an action, the API collects the permissions from the user's system groups and from their group on that board. If the action is in that set, it is allowed.

To find out whether someone is an admin outside any board, the API checks their system assignments. No board is involved, so no board membership table is needed.

### System groups

| Group | What it allows | Notes |
| --- | --- | --- |
| Super Admin | Every permission on every board, user and group | Created by a seed command. Can build custom groups, and assign groups to users or remove them. |
| Auditor | Read any board, user, group and the activity log. No create, update or delete. | Built-in, created by the seed. Shows how permissions combine into a read-only group. |
| User | Create boards and manage their own account | Given to every new account. |

All three are built-in: the seed creates them and they cannot be deleted. A Super Admin can also create custom system groups.

### Board groups

| Action | Owner | Admin | Editor | Viewer |
| --- | --- | --- | --- | --- |
| View the board and receive live updates | Yes | Yes | Yes | Yes |
| Edit board title and description | Yes | Yes | No | No |
| Invite members as Editor or Viewer, change their roles, remove them | Yes | Yes | No | No |
| Add, demote or remove Admins | Yes | No | No | No |
| Create, edit and move lists and cards, edit descriptions | Yes | Yes | Yes | No |
| Delete lists and cards | Yes | Yes | No | No |
| Comment, edit or delete own comments | Yes | Yes | Yes | No |
| Delete anyone's comment | Yes | Yes | No | No |
| Delete the board | Yes | No | No | No |

A Super Admin can do everything in this table on any board, including deleting the board, managing Admins and removing the Owner.

Each board has exactly one Owner, at first its creator. Board members cannot remove or demote the Owner; only a Super Admin can. If the Owner is removed or their account is deleted, ownership passes to another member automatically (FR-BRD-06). Admins cannot remove or demote other Admins. Viewers are read-only.

A visitor who is not signed in can only see the sign-up, log-in and email verification pages, and the page that an invitation link opens. A signed-in user who has not verified their email can create their own boards, but cannot invite anyone or join a board.

## What is not built or not checked in version 1.0.0

All 54 Must and all 14 Should requirements are built. Everything else is listed here, and stays in the tables below. The next steps are in the [roadmap](roadmap.md).

| Requirement | State |
| --- | --- |
| FR-COL-11 (invite by name), FR-RT-11 (drag with the keyboard), FR-RT-12 (who is viewing) | Not built. All three are "Could". |
| NFR-MNT-06 (Playwright tests) | Not built. The live card move between two browsers and two API containers was checked by hand. |
| NFR-PERF-02, NFR-PERF-03 (load test), NFR-PERF-05 (Lighthouse), NFR-RT-01 (time of live events) | Not measured yet. |
| NFR-UX-01 (WCAG 2.2 AA), NFR-UX-02 (all four browsers) | Not checked in full. The app was built and tried in Chromium. |
| Everything marked **(after AWS deployment)** | Not started, on purpose (ADR 0011). |

## Functional requirements

There are 72 functional requirements across 9 areas. 54 are Must: the capstone spec, the mentor review of 11 December 2026, and the rules needed to make them safe. The other 18 are Should or Could. Where a requirement names an Admin, the Owner can do it too. Where it names an Editor, Admins and the Owner can too. A Super Admin can do anything on any board.

### Authentication and account

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-AUTH-01 | A visitor can sign up with email, display name and password. | Must |
| FR-AUTH-02 | Email is unique and compared case-insensitively. | Must |
| FR-AUTH-03 | A user can log in and receives a short-lived access token (JWT) and a refresh token. | Must |
| FR-AUTH-04 | The app renews the access token silently while the refresh token is valid. | Must |
| FR-AUTH-05 | A user can log out, which revokes the refresh token. | Must |
| FR-AUTH-06 | Pages other than sign-up, log-in, email verification and accepting an invitation redirect to log-in when the user is not authenticated. | Must |
| FR-AUTH-07 | New accounts start unverified, stored as an `is_verified` flag on the user. A banner and the Settings page show the status. | Must |
| FR-AUTH-08 | The Settings page has a "Verify account" button that emails a single-use verification link, valid for 24 hours. | Must |
| FR-AUTH-09 | Opening the link marks the account verified and records when. | Must |
| FR-AUTH-10 | Unverified users cannot send invitations or accept them. The API rejects both with a clear message. | Must |
| FR-AUTH-11 | The verification email can be resent at most once per minute. | Should |
| FR-AUTH-12 | A user can edit their display name. Users are shown as a circle with their initials, built from the display name: the first letter of the first word and of the last word ("Hamza Naser" is HN), or the first and last letter when the name is one word ("Sara" is SA). No photos. | Could |

### Account settings

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-SET-01 | Each user's settings and preferences are stored as one JSON object on their account. | Must |
| FR-SET-02 | A Settings page shows and changes them: theme (light, dark or system), time zone, date format and dashboard sort order. The app is English only, so there is no language setting. | Must |
| FR-SET-03 | Missing settings fall back to defaults. Unknown or invalid settings are rejected. | Must |
| FR-SET-04 | Changed settings apply immediately, without logging in again. | Should |

### Boards

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-BRD-01 | A user can create a board with a title and optional description. The creator becomes its owner. | Must |
| FR-BRD-02 | The dashboard lists every board the user owns or is a member of, with the user's role on each. | Must |
| FR-BRD-03 | An Admin can edit the board title and description. | Must |
| FR-BRD-04 | Only the Owner or a Super Admin can delete a board, after a confirmation step. Deleting a board deletes its lists, cards, comments and invitations. | Must |
| FR-BRD-05 | A user who is not a member, and has no system group that can read boards, gets "not found" for that board, so its existence is not revealed. | Must |
| FR-BRD-06 | When the Owner is removed from a board by a Super Admin, or the Owner's account is deleted, ownership passes to the longest-standing Admin. If there is no Admin it goes to the longest-standing Editor, then Viewer. If the board has no other members, it is deleted. Members see the change live as `member.role_changed`. | Must |
| FR-BRD-07 | On the dashboard, a user can search their boards by title and description, and change the sort order (the same setting as in FR-SET-02). Boards shared by other people are in their own group. | Should |

### Collaboration and roles

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-COL-01 | An Admin can invite a person by email as Editor or Viewer. Only the Owner or a Super Admin can invite someone as Admin. Nobody can be invited as Owner. | Must |
| FR-COL-02 | Only verified users can send invitations. | Must |
| FR-COL-03 | The invitation is a real email. By default it is caught by Mailpit; with Gmail configured it reaches the real inbox (ADR 0014). It shows who sent it, who it is for, the board name, the role offered, the date sent, the expiry date and how long it is valid (for example, "valid for 7 days"). | Must |
| FR-COL-04 | The link is single-use and expires 7 days after it is sent. A pending invitation past its expiry date counts as expired. | Must |
| FR-COL-05 | To accept, the recipient must be signed in with a verified account that matches the invited email. Someone new signs up, verifies, then accepts. | Must |
| FR-COL-06 | Inviting an existing member, or someone who already has a pending invitation, is rejected with a clear message. | Must |
| FR-COL-07 | Admins can see pending invitations and revoke them. | Should |
| FR-COL-08 | Admins can change roles and remove members, within the limits of the board groups table. | Must |
| FR-COL-09 | A removed member loses access immediately, is unassigned from all cards on that board, and is disconnected from its live updates. | Must |
| FR-COL-10 | A member can leave a board, except the Owner. | Should |
| FR-COL-11 | When inviting, the user can pick a person by name. Only people who already share a board with them are suggested, and their email is never shown. | Could |

### Lists

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-LST-01 | An Editor or Admin can add a list to a board with a title. | Must |
| FR-LST-02 | An Editor or Admin can rename a list. | Must |
| FR-LST-03 | An Admin can delete a list after confirmation, which deletes its cards. | Must |
| FR-LST-04 | An Editor or Admin can reorder lists by drag-and-drop. | Should |

### Cards

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-CRD-01 | An Editor can add a card to a list with a title. | Must |
| FR-CRD-02 | A card has a title, description, due date and assignees. | Must |
| FR-CRD-03 | Clicking a card opens a modal showing all its details, and the modal has its own shareable URL. | Must |
| FR-CRD-04 | An Editor can edit a card's title and description. | Must |
| FR-CRD-05 | An Editor can set, change or clear the due date. The due date is a calendar date with no time. A card is overdue when today's date, in the user's time zone, is after its due date, and overdue cards are visibly marked. | Must |
| FR-CRD-06 | An Editor can assign and unassign board members. Only board members can be assigned. | Must |
| FR-CRD-07 | An Admin can delete a card after confirmation. | Must |
| FR-CRD-08 | If two users save the same card at the same time, the second save is rejected and the user sees the latest version. | Should |

### Real-time collaboration

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-RT-01 | An Editor can drag a card within a list or to another list on the same board. | Must |
| FR-RT-02 | The card moves on screen immediately. If the server rejects the move, it returns to its old place with a message. | Must |
| FR-RT-03 | The new order is saved and is the same after a page refresh. | Must |
| FR-RT-04 | Every change to a board appears live for all members viewing it, without refreshing: cards, lists, comments, members and the board itself. | Must |
| FR-RT-05 | Every live message uses an event type from the fixed list of board events below. | Must |
| FR-RT-06 | Viewers cannot drag cards. The UI shows no drag handles and the server rejects the move. | Must |
| FR-RT-07 | A member whose access is removed, or whose role changes, sees the change at once: they are disconnected or their screen switches to the new role's abilities. | Must |
| FR-RT-08 | When a board is deleted, everyone viewing it returns to the dashboard with a message. | Must |
| FR-RT-09 | After a lost connection, the board reconnects and reloads its latest state automatically. | Should |
| FR-RT-10 | The card modal has a "Move" action to pick the target list and position without dragging. | Should |
| FR-RT-11 | Drag-and-drop can be done with the keyboard. | Could |
| FR-RT-12 | The board shows which members are viewing it right now. | Could |

### Board events and admin events

Events are a fixed set, defined once as one enum in the backend (`ActivityEvent` in Python, `activity_event` in PostgreSQL) and generated into the frontend types. There are two kinds:

- **Board events** are sent live to everyone viewing the board, and saved in the activity log (except presence events).
- **Admin events** are changes of permission groups and of accounts by an admin. They belong to no board, are never sent live, and are only saved in the activity log.

Each live message carries the event key, board ID, the user who made the change, the time, and a payload.

**Board events**

| Event key | Sent when | Main payload fields |
| --- | --- | --- |
| `board.updated` | Title or description changes | changes |
| `board.deleted` | The Owner or a Super Admin deletes the board | none (every message has the board ID) |
| `list.created` | A list is added | list |
| `list.updated` | A list is renamed | list ID, title |
| `list.moved` | A list is reordered | list ID, the list it goes after (null = first) |
| `list.deleted` | A list is deleted | list ID |
| `card.created` | A card is added | card |
| `card.updated` | Title, description, due date or assignees change | card ID, version, changes |
| `card.moved` | A card is dragged or moved | card ID, from list, to list, the card it goes after (null = first), version |
| `card.deleted` | A card is deleted | card ID |
| `comment.created` | A comment is added | card ID, comment |
| `comment.updated` | A comment is edited | card ID, comment ID, body |
| `comment.deleted` | A comment is deleted | card ID, comment ID |
| `member.added` | Someone accepts an invitation | the member: user ID, name, role (never the email) |
| `member.role_changed` | A member's role changes, including when ownership passes to them | user ID, new role |
| `member.removed` | A member is removed or leaves | user ID |
| `presence.joined` | A member opens the board (stretch) | user ID |
| `presence.left` | A member closes the board (stretch) | user ID |

**Admin events** (activity log only)

| Event key | Recorded when | Main payload fields |
| --- | --- | --- |
| `group.created` | A Super Admin creates a custom group | group, permissions |
| `group.updated` | A group is renamed or its permissions change | group ID, changed fields |
| `group.deleted` | A custom group is deleted | group ID, name |
| `group.assigned` | A system group is given to a user | user ID, group ID |
| `group.unassigned` | A system group is taken from a user | user ID, group ID |
| `user.updated` | An admin changes the display name of a user | user ID, which fields changed (never the name itself) |
| `user.deactivated` | An admin blocks an account | user ID |
| `user.activated` | An admin lets a blocked account in again | user ID |
| `user.deleted` | An admin deletes an account | user ID |

**What the activity log saves.** The payload is the same as in the tables above, except:

| Event key | Payload in the log | Why |
| --- | --- | --- |
| `board.deleted` | title | Nothing else remembers it |
| `list.deleted`, `card.deleted` | also the title | The same |
| `card.updated` when somebody is assigned or unassigned | card ID, `assigned_user_id` or `unassigned_user_id` | Says what happened, without names |
| `comment.created`, `comment.updated` | card ID, comment ID | The text of a deleted comment must really be gone |
| `member.added` | user ID, role | No names |

### Comments

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-CMT-01 | An Editor or Admin can add a comment to a card. | Must |
| FR-CMT-02 | Comments show author, time, and an "edited" mark when changed, newest first. | Must |
| FR-CMT-03 | Authors can edit and delete their own comments. Admins can delete any comment. | Must |
| FR-CMT-04 | Long comment threads load in pages. | Should |

### Administration and permission groups

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-ADM-01 | The first Super Admin is created by a seed command, never through sign-up. | Must |
| FR-ADM-02 | A Super Admin can view, edit and delete any board, list, card and user. Editing a user means changing the display name, and deactivating or activating the account; never the email or password. They can view and delete any comment, but not edit it: only its author can (FR-CMT-03), because a comment shows its author's name. | Must |
| FR-ADM-03 | A Super Admin can create, rename and delete custom system groups by choosing permissions from the permission list. Nobody can put a permission in a group that they do not have themselves. | Must |
| FR-ADM-04 | A Super Admin can assign system groups to users and remove them. Nobody can give or take away a group with a permission that they do not have themselves. The User group cannot be taken away. | Must |
| FR-ADM-05 | A user with a read-only system group, such as Auditor, can open any board or user, but every create, update and delete is rejected. | Must |
| FR-ADM-06 | Built-in groups (Super Admin, Auditor, User, Owner, Admin, Editor, Viewer) cannot be changed or deleted, and at least one Super Admin with an active account must always exist. | Must |
| FR-ADM-07 | An admin page lists users with their system groups and verification status. It has a search by name and email, and a filter that shows only the users with one system group. The groups page has a link to the users of each system group. | Should |
| FR-ADM-08 | Every change of a group, an assignment or somebody's account records who made it and when, as an admin event in the activity log. | Should |
| FR-ADM-09 | An admin activity page lists board events and admin events, newest first, filterable by board, user and event type. Only groups with the `activity.read` permission (Super Admin, Auditor) can open it. | Should |
| FR-ADM-10 | An admin page lists every board, newest first, with its Owner and how many members and cards it has. A search looks in the title and in the name and email of the Owner. A click opens the board, with a link back to this list, and another link opens its activity. Only system groups with the `board.view` permission (Super Admin, Auditor) can open it. | Should |

## Non-functional requirements

Each quality requirement has a number or a pass/fail check, so it can be verified in CI or in the live review. The categories follow the AWS Well-Architected pillars, plus code quality and usability. For now the app runs only locally (ADR 0011). Targets marked **(after AWS deployment)** are checked once the app is deployed.

### Performance

| ID | Requirement | Target and how it is checked |
| --- | --- | --- |
| NFR-PERF-01 | A dragged card moves on screen with no visible wait. | Under 100 ms, because the UI updates before the server responds. |
| NFR-PERF-02 | API reads are fast under normal load. | 95% of read requests under 300 ms with 50 concurrent users, measured with a load test (k6 or Locust). |
| NFR-PERF-03 | API writes are fast under normal load. | 95% of write requests under 500 ms in the same test. |
| NFR-PERF-04 | Opening a board loads it in one request, served from Redis when cached. | Full board view in 1 API call. Cached response under 50 ms on the server. |
| NFR-PERF-05 | Pages load and respond quickly in the browser. | Core Web Vitals "good": LCP 2.5 s or less, INP 200 ms or less, CLS 0.1 or less, checked with Lighthouse. |

### Real-time

| ID | Requirement | Target and how it is checked |
| --- | --- | --- |
| NFR-RT-01 | Other members see a change quickly. | 95% of live events arrive within 1 second of the save. |
| NFR-RT-02 | Live events reach users connected to any API container. | Verified with 2 API containers in Docker Compose and 2 browsers. |
| NFR-RT-03 | Connections survive idle periods and drops. | Ping every 25 to 30 seconds. Reconnect with backoff of 1, 2, 4 seconds, capped at 30. |

### Security

| ID | Requirement | Target and how it is checked |
| --- | --- | --- |
| NFR-SEC-01 | Passwords are never stored in plain text. | Hashed with argon2 or bcrypt. Minimum length 8 characters. |
| NFR-SEC-02 | Tokens are short-lived and stored safely. | Access token: 15 minutes, held in memory. Refresh token: 7 days, in an httpOnly, Secure, SameSite=Lax cookie. Locally, the Vite dev server (or nginx in Docker) forwards `/api` to the API, so the browser sees one address and sends the cookie. |
| NFR-SEC-03 | Stolen refresh tokens are detected. | Each refresh rotates the token. Reusing an old token revokes all of that user's sessions. |
| NFR-SEC-04 | Log-in and sign-up resist brute force. | At most 5 attempts per minute per IP address, and separately at most 5 per minute per email, using two Redis counters. |
| NFR-SEC-05 | Every endpoint checks permissions through permission groups, never by role name. | Automated test covers every built-in group against every endpoint. A user who cannot read a board gets 404 for it; a member who lacks the permission gets 403. Admin pages return 403 to users without access. |
| NFR-SEC-06 | Permission changes take effect at once. | A user's permission set is cached in Redis and cleared whenever their groups or a group's permissions change. |
| NFR-SEC-07 | All input is validated. | Pydantic schemas with maximum lengths: title 200, card description 10,000, board description 2,000, comment 5,000 characters. The settings JSON is validated against a schema and limited to 16 KB. |
| NFR-SEC-08 | Injection and XSS are prevented. | SQL only through the ORM. All user text (titles, descriptions, comments) is plain text: no Markdown or HTML is rendered, and React escapes it, so no sanitizer library is needed. |
| NFR-SEC-09 | Traffic and secrets are protected. | Secrets only in environment variables, never in git: `.env` is git-ignored and `.env.example` has placeholders. Secret scanning (gitleaks) in CI. **(after AWS deployment)** HTTPS only, secrets in AWS Parameter Store or Secrets Manager. |
| NFR-SEC-10 | Invitation and verification links cannot be guessed or reused. | Random token; only its SHA-256 hash is stored (in `invitations.token_hash`, and as the Redis key for verification). Single use. Invitations expire in 7 days, verification links in 24 hours. |
| NFR-SEC-11 | Invitations cannot be used to send spam. | At most 20 invitation emails per hour per user, counted in Redis. |

### Reliability and data

| ID | Requirement | Target and how it is checked |
| --- | --- | --- |
| NFR-REL-01 | The service reports its own health. | Liveness and readiness endpoints, the second checking the database and Redis. Used by Docker Compose health checks, and by the load balancer after AWS deployment. |
| NFR-REL-02 | Concurrent edits never silently overwrite each other. | Version check on cards. A stale save gets HTTP 409. |
| NFR-REL-03 | Database changes are safe to deploy and roll back. | Every schema change is an Alembic migration that keeps the previous release working. CI fails if a migration is missing. |
| NFR-REL-04 | Data can be restored. | **(after AWS deployment)** Daily automated RDS backups kept for 7 days. |
| NFR-REL-05 | Data stays consistent. | Foreign keys, unique constraints and cascade deletes in the database. All times stored in UTC. |
| NFR-REL-06 | Errors are predictable. | One JSON error format: `{"error": {"code", "message", "details", "request_id"}}`. `details` says what went wrong, e.g. which field failed validation. No stack traces sent to users. |

### Observability

| ID | Requirement | Target and how it is checked |
| --- | --- | --- |
| NFR-OBS-01 | Every request can be traced. | Structured JSON logs with request ID, user ID, path, status and duration. |
| NFR-OBS-02 | Logs never contain secrets. | No passwords, tokens or full request bodies. Checked in code review. |
| NFR-OBS-03 | Problems are noticed. | **(after AWS deployment)** CloudWatch alarm on server errors. Log retention 7 days. |

### Maintainability and testing

| ID | Requirement | Target and how it is checked |
| --- | --- | --- |
| NFR-MNT-01 | Code follows a layered structure. | Routers, services and repositories are separate. No database access in routers. |
| NFR-MNT-02 | Code is clean and typed. | Zero lint and type errors (ruff, mypy, ESLint, tsc) on main. CI runs these on every PR, and a PR is merged only when CI is green. |
| NFR-MNT-03 | Frontend and backend agree on the API. | TypeScript types are generated from the OpenAPI schema with openapi-typescript. CI fails if they are out of date. |
| NFR-MNT-04 | Event types and permission keys are defined in one place. | Python enums for activity events (board and admin events) and permissions, generated into the frontend types. An unknown event or permission key fails validation. |
| NFR-MNT-05 | Business logic is tested. | At least 80% line coverage on backend services. Measured on 23 Dec 2026: 99%. |
| NFR-MNT-06 | Main user journeys work end to end. | 5 Playwright tests, including a live card move between two browsers and an invitation accepted by a verified user. |
| NFR-MNT-07 | Decisions and history are traceable. | Conventional Commits, one small PR per change that lists the requirement IDs it covers, and an ADR for each major decision. |

### Usability and accessibility

| ID | Requirement | Target and how it is checked |
| --- | --- | --- |
| NFR-UX-01 | Core flows are accessible. | Log-in, dashboard and board view meet WCAG 2.2 level AA, including visible keyboard focus. |
| NFR-UX-02 | The app works on common screen sizes. | Usable from 768 px wide (tablet) upwards on current Chrome, Firefox, Safari and Edge. |
| NFR-UX-03 | Users always know what is happening. | Loading, empty and error states on every page, plus a "Reconnecting" banner for the live connection. |

### Deployment and cost

| ID | Requirement | Target and how it is checked |
| --- | --- | --- |
| NFR-OPS-01 | The project runs locally with one command. | A fresh clone runs with docker compose and the README alone. |
| NFR-OPS-02 | Deployment is automated. | **(after AWS deployment)** Merging to main deploys to AWS through GitHub Actions using OIDC, with no stored AWS keys. |
| NFR-OPS-03 | The API can scale out. | Locally: 2 API containers run side by side in Docker Compose (see NFR-RT-02). **(after AWS deployment)** ECS service scales from 1 to 2 containers on CPU load. |
| NFR-OPS-04 | Spending stays under control. | **(after AWS deployment)** AWS Budgets alerts at $10 and $20 a month. No NAT Gateway. Resources tagged and torn down when idle. |

## Data model

The schema has 13 tables in PostgreSQL. Access control lives in four permission tables instead of a board membership table, and labels are not part of the model. Every table has a UUID `id`, and the main tables have `created_at` and `updated_at`.

| Table | Key columns | Notes |
| --- | --- | --- |
| `users` | email, password\_hash, display\_name, is\_verified, verified\_at, is\_active, settings | `settings` is a JSONB object of preferences with defaults. `is_verified` is the verification flag. |
| `refresh_tokens` | user\_id, token\_hash, expires\_at, revoked\_at, replaced\_by | One row per issued refresh token, for rotation and reuse detection. |
| `permissions` | key, description | One row per action, such as `card.create`. Seeded from the permissions enum. |
| `permission_groups` | key, name, scope (system or board), is\_builtin, created\_by | Super Admin, Auditor, User, Owner, Admin, Editor, Viewer, plus custom groups. |
| `permission_group_permissions` | group\_id, permission\_id | Which permissions each group holds. |
| `user_group_assignments` | user\_id, group\_id, board\_id (empty for system groups), granted\_by | Who holds which group, and where. At most one board group per user per board. |
| `boards` | owner\_id, title, description | The Owner also holds the Owner group on the board. Both always change together, in one transaction. |
| `invitations` | board\_id, invited\_by, email, group\_id, token\_hash, status, sent\_at, expires\_at, accepted\_by, responded\_at | Holds everything the invitation email shows. `group_id` is the role offered (Admin, Editor or Viewer). At most one pending invitation per board and email. |
| `lists` | board\_id, title, position | Fractional position for ordering. |
| `cards` | list\_id, board\_id, title, description, due\_date, position, version | `due_date` is a date with no time. `version` supports the concurrent-edit check. |
| `card_assignees` | card\_id, user\_id | Links cards to the members assigned to them. |
| `comments` | card\_id, author\_id, body, edited\_at |  |
| `activity_log` | board\_id (empty for admin events), actor\_id, event, payload | `event` uses the activity events enum. Shown on the admin activity page. |

Verification tokens are kept in Redis with a 24-hour expiry rather than in a table, since they are short-lived and single use. Only the token's hash is stored.

## Constraints and assumptions

**Constraints**

- Backend: FastAPI, SQLAlchemy, Alembic, PostgreSQL and Redis, as the capstone spec requires. FastAPI was confirmed by my mentor over Flask.
- Frontend: React with TypeScript.
- Hosting: local first. The whole app runs with Docker Compose. Deployment to AWS (ECS, ECR, auto-scaling, CI/CD and cost optimization, my remaining AWS training topics) comes later, when I decide to deploy.
- One developer, so the scope must fit the internship timeline.
- Assessment is by code review and live review, so the repository, history and documentation are part of the deliverable.
- The mentor review on 11 December 2026 set these decisions: real time covers every board change; access uses system and board permission groups instead of a role on board membership; accounts must be verified by email; user settings are a JSON field; labels and notifications are dropped; board events are a fixed enum.

**Assumptions**

- Up to about 50 users online at once during the demo and testing. The targets above are set for that load.
- Boards hold at most a few hundred cards, so the whole board can load in one request.
- English only, desktop and tablet browsers.
- Invitation and verification emails are sent over SMTP (ADR 0014). Mailpit catches them by default, for coding, tests and fresh clones. With a Gmail App Password in `.env` they reach real inboxes, locally or on AWS. AWS SES is an option only if a domain is bought: new SES accounts start in a sandbox that only delivers to verified addresses, and a free address like Gmail as sender often lands in spam.
- Times are shown in the time zone from the user's settings, or the browser's time zone if none is set.

## Out of scope and stretch goals

**Out of scope for this capstone**

- Card labels.
- Notifications, including due-date reminder emails.
- Mobile apps and offline mode.
- File attachments on cards.
- Social log-in (Google, GitHub) and password reset by email.
- Checklists, card templates, board templates and archived items.
- Search across boards.
- Moving cards between different boards.
- Transferring board ownership by hand. Ownership only passes automatically (FR-BRD-06).
- Board backgrounds and user avatars. Users are shown by their initials.
- Languages other than English.
- Deployment to AWS, for now. It is planned for later (ADR 0011).

**Stretch goals, if time allows**

- Presence icons (members' initials) showing who is viewing a board (FR-RT-12).
- Keyboard drag-and-drop (FR-RT-11).
- Infrastructure as code with Terraform or AWS CDK.

## Research notes and references

The targets above come from published standards and guidance rather than guesses. This table shows what each source says and which requirements it shaped.

| Source | What I found | Requirements it shaped |
| --- | --- | --- |
| [NIST: Role-Based Access Control FAQ](https://csrc.nist.gov/projects/role-based-access-control/faqs) | In RBAC a role is a collection of permissions, and users get permissions only through the roles assigned to them. | Users, roles and permissions; FR-ADM-01 to FR-ADM-10; NFR-SEC-05, NFR-SEC-06 |
| [PostgreSQL: JSON types](https://www.postgresql.org/docs/current/datatype-json.html) | `jsonb` is stored in a binary format that is faster to process than `json` and supports indexing. | FR-SET-01 to FR-SET-04, the `users.settings` column |
| [AWS: SES sandbox and production access](https://docs.aws.amazon.com/ses/latest/dg/getting-started-sending.html) | New accounts can only send to verified addresses, up to 200 messages a day, until production access is granted. | FR-COL-03, FR-AUTH-08, the email assumption |
| [Nielsen Norman Group: response time limits](https://www.nngroup.com/articles/website-response-times/) | About 0.1 s feels instant, 1 s keeps the user's flow, and after 10 s attention drifts. | NFR-PERF-01, NFR-RT-01, FR-RT-02 |
| [web.dev: Core Web Vitals thresholds](https://web.dev/articles/defining-core-web-vitals-thresholds) | Google's "good" thresholds are LCP 2.5 s or less, INP 200 ms or less and CLS 0.1 or less, at the 75th percentile. | NFR-PERF-05 |
| [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/) | A checklist of testable security requirements for web apps. The current stable version is 5.0.0, released in May 2025. | NFR-SEC-01 to NFR-SEC-11, used as the security review checklist |
| [Auth0: refresh token rotation](https://auth0.com/docs/secure/tokens/refresh-tokens/refresh-token-rotation) | Every refresh issues a new refresh token. If an old one is used again, the whole token family is revoked, because that signals theft. | NFR-SEC-02, NFR-SEC-03 |
| [W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/) and [What's new in 2.2](https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/) | WCAG 2.2 is the current W3C Recommendation. It adds 9 criteria over 2.1, including visible keyboard focus and an alternative for people who cannot drag accurately. | NFR-UX-01, FR-RT-10, FR-RT-11 |
| [AWS Well-Architected Framework](https://docs.aws.amazon.com/wellarchitected/latest/framework/definitions.html) | Six pillars: operational excellence, security, reliability, performance efficiency, cost optimization and sustainability. | The non-functional categories, NFR-OPS-01 to NFR-OPS-04 |

**Design decisions taken from this research** (each has its own ADR in `docs/adr/`):

- Access control is RBAC with permission groups at two scopes, system and board, stored in one assignments table. This replaces a role column on board membership and makes "is this user an admin anywhere?" a single lookup.
- User settings live in one JSONB column, validated by a schema in the API, rather than a column or table row per setting.
- Board events and admin events are one fixed enum, shared by the API, the frontend and the activity log.
- Cards and lists store fractional positions, so a move updates one row instead of renumbering a whole list.
- The access token stays in memory and the refresh token in an httpOnly cookie, so the refresh token is out of reach of page scripts and the access token is much harder to steal through XSS than if it were in localStorage.
- Live updates use WebSockets with Redis publish/subscribe, so events reach users connected to any API container.
