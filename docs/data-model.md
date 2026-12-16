# Data model

PostgreSQL, 13 tables. Every `id` is a UUID. All times are `timestamptz` in UTC. The one exception is `cards.due_date`, which is a `date` (a day with no time).

![Boardly ERD](images/boardly-erd-v3.png)

> The ERD image (v3) is older than the changes of 16 Dec 2026. The tables below are correct. The image still shows `due_date` as a timestamp, `expired` as an invitation status, `activity_log.board_id` as required and the enum name `board_event`. Regenerate it as v4.

## Tables

### Accounts

**`users`**

| Field | Type | Notes |
|---|---|---|
| id | uuid | PK |
| email | citext | unique, case-insensitive |
| password_hash | text | argon2 or bcrypt |
| display_name | varchar(100) | UI shows initials from it (no avatars) |
| is_verified | boolean | default false; unverified users cannot send or accept invitations |
| verified_at | timestamptz | null until verified |
| is_active | boolean | default true; a Super Admin can deactivate an account |
| settings | jsonb | default `{}`; preferences (theme, time zone, date format, dashboard sort), validated by a Pydantic schema, max 16 KB |
| created_at, updated_at | timestamptz | |

**`refresh_tokens`**

| Field | Type | Notes |
|---|---|---|
| id | uuid | PK |
| user_id | uuid | FK → users |
| token_hash | text | unique; the token itself is never stored |
| expires_at | timestamptz | 7 days after creation |
| revoked_at | timestamptz | null while active |
| replaced_by | uuid | FK → refresh_tokens; the token issued when this one was rotated |
| created_at | timestamptz | |

Email verification tokens are not a table: they live in Redis with a 24-hour expiry. The Redis key is the SHA-256 hash of the token, never the token itself, and the value is the user ID. Using the link deletes the key, so it works only once.

### Access control

**`permissions`** — one row per action, seeded from the Python permissions enum.

| Field | Type | Notes |
|---|---|---|
| id | uuid | PK |
| key | varchar(60) | unique, e.g. `card.delete` |
| description | text | |

**`permission_groups`** — roles.

| Field | Type | Notes |
|---|---|---|
| id | uuid | PK |
| key | varchar(60) | unique, e.g. `board_editor` |
| name | varchar(100) | display name |
| scope | enum `system` \| `board` | where the group applies |
| is_builtin | boolean | built-in groups cannot be deleted: Super Admin, Auditor, User, Owner, Admin, Editor, Viewer |
| created_by | uuid | FK → users, null for seeded groups |
| created_at, updated_at | timestamptz | |

**`permission_group_permissions`** — which permissions each group has.

| Field | Type | Notes |
|---|---|---|
| group_id | uuid | PK, FK → permission_groups |
| permission_id | uuid | PK, FK → permissions |

**`user_group_assignments`** — who has which group, and where.

| Field | Type | Notes |
|---|---|---|
| id | uuid | PK |
| user_id | uuid | FK → users |
| group_id | uuid | FK → permission_groups |
| board_id | uuid | FK → boards; **null = system-wide** |
| granted_by | uuid | FK → users, null when automatic (e.g. board creator) |
| created_at | timestamptz | |

Constraints: unique `(user_id, board_id)` when `board_id` is set (one role per board); unique `(user_id, group_id)` when `board_id` is null.

The group's scope must match: board groups need a `board_id`, system groups must not have one. The scope is stored in `permission_groups`, and a database `CHECK` can only see one row of one table, so this rule is checked in the service layer before saving. Tests cover both wrong cases.

### Boards

**`boards`**

| Field | Type | Notes |
|---|---|---|
| id | uuid | PK |
| owner_id | uuid | FK → users; the owner also holds the Owner group on this board |
| title | varchar(200) | |
| description | text | nullable |
| created_at, updated_at | timestamptz | |

The Owner is stored in two places: `boards.owner_id` and an Owner row in `user_group_assignments`. They must always agree. Only one service function, `transfer_ownership`, changes the Owner, and it updates both in one database transaction. When the Owner is removed or their account is deleted, the new Owner is the longest-standing Admin, then Editor, then Viewer (earliest `user_group_assignments.created_at`). If there is nobody, the board is deleted (FR-BRD-06).

**`invitations`**

| Field | Type | Notes |
|---|---|---|
| id | uuid | PK |
| board_id | uuid | FK → boards |
| invited_by | uuid | FK → users |
| email | citext | the invited address |
| group_id | uuid | FK → permission_groups; the role offered: Admin, Editor or Viewer, never Owner (checked in the service layer) |
| token_hash | text | unique; SHA-256 of the token; single use |
| status | enum `pending` \| `accepted` \| `revoked` | "expired" is not stored: a `pending` invitation whose `expires_at` has passed counts as expired |
| sent_at | timestamptz | shown in the email |
| expires_at | timestamptz | sent_at + 7 days; shown in the email with the duration |
| accepted_by | uuid | FK → users, null until accepted |
| responded_at | timestamptz | when the invitation was closed: accepted by the invitee, or revoked by an Admin |

Constraints: unique `(board_id, email)` where `status = 'pending'` (a partial unique index), so the same person cannot have two pending invitations to one board, even if two requests arrive at the same moment.

### Content

**`lists`**: id, board_id (FK), title varchar(200), position numeric (fractional ordering), created_at, updated_at.

**`cards`**: id, list_id (FK), board_id (FK, copied for fast permission checks), title varchar(200), description text, due_date date (a day with no time, so it shows the same for every time zone), position numeric, version integer (optimistic locking: stale update → 409), created_at, updated_at.

**`card_assignees`**: card_id (PK, FK), user_id (PK, FK). Assignees must be board members.

**`comments`**: id, card_id (FK), author_id (FK → users), body text (max 5,000 chars), edited_at, created_at.

### Activity

**`activity_log`**: id, board_id (FK, **nullable**: null for admin events such as `group.assigned`), actor_id (FK → users), event (PostgreSQL enum `activity_event`), payload jsonb, created_at. Every board event (except presence) and every admin event is saved here. Shown on the admin activity page (FR-ADM-09).

## Mermaid version (renders on GitHub)

```mermaid
erDiagram
  USERS ||--o{ REFRESH_TOKENS : has
  USERS ||--o{ USER_GROUP_ASSIGNMENTS : holds
  PERMISSION_GROUPS ||--o{ USER_GROUP_ASSIGNMENTS : "assigned as"
  BOARDS |o--o{ USER_GROUP_ASSIGNMENTS : "scopes (null = system)"
  PERMISSION_GROUPS ||--o{ PERMISSION_GROUP_PERMISSIONS : contains
  PERMISSIONS ||--o{ PERMISSION_GROUP_PERMISSIONS : "included in"
  USERS ||--o{ BOARDS : owns
  BOARDS ||--o{ INVITATIONS : has
  USERS ||--o{ INVITATIONS : sends
  PERMISSION_GROUPS ||--o{ INVITATIONS : "role offered"
  BOARDS ||--o{ LISTS : has
  LISTS ||--o{ CARDS : has
  BOARDS ||--o{ CARDS : has
  CARDS ||--o{ CARD_ASSIGNEES : has
  USERS ||--o{ CARD_ASSIGNEES : "assigned to"
  CARDS ||--o{ COMMENTS : has
  USERS ||--o{ COMMENTS : writes
  BOARDS |o--o{ ACTIVITY_LOG : "records (null = admin event)"
  USERS ||--o{ ACTIVITY_LOG : does
```
