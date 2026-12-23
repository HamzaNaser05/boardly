# Permissions

Boardly uses role-based access control (RBAC). A **permission** is one action (`card.delete`). A **permission group** (role) is a named set of permissions. A **group assignment** gives a user a group, either on one board or system-wide.

## Two questions

1. **What can each group do?** → `permission_groups` + `permission_group_permissions` + `permissions`.
2. **Who has which group, and where?** → `user_group_assignments`. `board_id` null means everywhere.

## How a request is checked

1. Load the user. If `is_active` is false → reject.
2. Feature rules that are not permissions run here, e.g. inviting requires `is_verified = true`.
3. Find the permission key for the action (e.g. `card.delete`).
4. Collect the user's groups: assignments where `board_id` = this board **or** `board_id` is null.
5. If any of those groups has the permission → allow. Otherwise → reject:
   - **404** if the user cannot read the board at all (not a member, and no system group that reads boards), so its existence is not revealed.
   - **403** if they can read the board but lack this permission, e.g. a Viewer deleting a card.
   - **403** for admin pages (e.g. `/api/v1/admin/users`) when the user lacks the permission. These pages are not secret.

Steps 3–5 are one FastAPI dependency (in `apps/api/app/core/dependencies.py`). It always asks for a permission key, never a role name:

- `require_board_permission(PermissionKey.CARD_DELETE)` is for URLs with a `{board_id}`. It counts system groups and the user's group on that board, and answers 401, 404 or 403 as above. A board that does not exist also gives 404, so nobody can find out which boards exist.
- `require_permission(PermissionKey.GROUP_VIEW)` is for pages that are not about one board, like the admin pages. Only system groups count, and a missing permission gives 403.

Both return the logged-in user. Where the permission set comes from is described in "The permission cache" below.

One endpoint on a board has no permission key: accepting an invitation. The user is not a member yet, so the token from the email and a matching verified account decide instead (FR-COL-05).

Extra rules that depend on the target user stay in the service layer:
- Only a Super Admin can remove or demote the Owner. Board members cannot.
- Only the Owner or a Super Admin can add, demote or remove Admins.
- Admins cannot remove other Admins.
- An invitation can offer Admin, Editor or Viewer, never Owner.
- Only the Owner or a Super Admin (`member.manage_admins`) can send an invitation that offers Admin, or revoke one.
- You can only put a permission in a custom group if you have it yourself, system-wide. Otherwise someone with only `group.update` could add any permission to their own group and make themselves as strong as a Super Admin. Renaming a group and taking a permission away do not need it: they give nobody more power.
- You can only give a system group to a user, or take it away, if you have all its permissions yourself. Otherwise someone with only `group.assign` could make themselves a Super Admin, or take the group from another Super Admin.
- You can only change, deactivate, activate or delete a user if you have all the permissions of their system groups. Otherwise someone with only `user.delete` could block a Super Admin. Nobody can deactivate or delete themselves.
- At least one Super Admin with an active account must always stay (FR-ADM-06). A deactivated one does not count, because they cannot log in.
- Nobody can take away the User group: the seed would give it back at the next start.
- Built-in groups cannot be changed or deleted, not even by a Super Admin: the seed would set them back at the next start.
- An assignment's group scope must match its `board_id` (board group → board set, system group → no board).

**Changing the Owner.** The Owner is stored in `boards.owner_id` and as an Owner assignment. Only `transfer_ownership` changes it, updating both in one transaction. When a Super Admin removes or demotes the Owner, or the Owner's account is deleted, ownership passes to the longest-standing Admin, then Editor, then Viewer (deactivated accounts last). If nobody is left, the board is deleted (FR-BRD-06); demoting an Owner who is alone is refused. To recognise a Super Admin without checking a group name, the service asks for `member.manage_admins` system-wide.

"Is this user an admin outside any board?" → look for their assignments with `board_id` null whose group has scope `system`.

## Built-in groups

### System

| Group | Allows |
|---|---|
| Super Admin | Every permission on every board, user and group. Assigns and removes groups for users. The first one is created by a seed command. |
| Auditor | Read any board, user, group and the activity log (`activity.read`); nothing else. |
| User | Create boards, manage own account. Given to every new account. |

All three are built-in: the seed creates them and they cannot be deleted. A Super Admin can create more (custom) system groups. The endpoints are in `docs/api.md`, and the rules in `apps/api/app/services/groups.py`.

### Board

| Action | Owner | Admin | Editor | Viewer |
|---|---|---|---|---|
| View the board and receive live updates | Yes | Yes | Yes | Yes |
| Edit board title and description | Yes | Yes | No | No |
| Invite members as Editor or Viewer, change their roles, remove them | Yes | Yes | No | No |
| Add, demote or remove Admins | Yes | No | No | No |
| Create, edit and move lists and cards, edit descriptions | Yes | Yes | Yes | No |
| Delete lists and cards | Yes | Yes | No | No |
| Comment, edit or delete own comments | Yes | Yes | Yes | No |
| Delete anyone's comment | Yes | Yes | No | No |
| Delete the board | Yes | No | No | No |

A Super Admin can do everything in this table on any board, and can also remove the Owner.

**Nobody can edit someone else's comment, not even a Super Admin** (FR-CMT-03): the new words would show the author's name. That is why there is a `comment.delete_any` key and no `comment.update_any`. "Own" is checked in the service, after the permission: someone who becomes a Viewer cannot edit or delete their old comments any more.

## Permission keys

The keys are one Python enum, `PermissionKey` in `apps/api/app/core/permissions.py`, with a description for each. The built-in groups are defined in `apps/api/app/core/builtin_groups.py`. Both are copied into the database by the seed (below).

| Key | Allows |
|---|---|
| `board.create` | Create boards |
| `board.view` | View a board with its lists, cards and comments |
| `board.update` | Edit a board's title and description |
| `board.delete` | Delete a board |
| `member.manage` | Invite members as Editor or Viewer, change roles, remove members |
| `member.manage_admins` | Add, demote or remove Admins |
| `list.create` / `list.update` / `list.delete` | Add, rename and reorder, delete lists |
| `card.create` / `card.update` / `card.delete` | Add; edit, move, assign and set the due date; delete cards |
| `comment.create` | Comment on cards |
| `comment.update_own` / `comment.delete_own` | Edit or delete your own comments |
| `comment.delete_any` | Delete anyone's comment |
| `user.view` / `user.update` / `user.delete` | View any user; change their display name; delete, deactivate or activate them |
| `group.view` / `group.create` / `group.update` / `group.delete` | View, create, change, delete custom system groups |
| `group.assign` | Give system groups to users and take them away |
| `activity.read` | Read the admin activity log |

How the groups use them:

- **Super Admin:** every key.
- **Auditor:** `board.view`, `user.view`, `group.view`, `activity.read`. A system group counts on every board, so `board.view` lets an Auditor open any board, and read the admin list of every board. It has no key that creates, changes or deletes anything.
- **User:** `board.create` only. Changing your own name and settings needs a log-in, not a key.
- **Owner, Admin, Editor, Viewer:** the board table above. Each one has everything the one below it has.

## The seed

`seed_permissions` (in `apps/api/app/services/permission_seed.py`) makes the database match the code. It runs when the API starts, and by hand with `uv run python -m scripts.seed` inside `apps/api/`. It is safe to run again and again.

- It adds a `permissions` row for every key, and the seven built-in groups (`is_builtin = true`).
- The code is the source of truth for built-in groups: each one ends up with exactly the permissions in `builtin_groups.py`, so a permission added or taken away in the code reaches the database on the next start.
- It never deletes a permission row or a group. A key removed from the code stays in the table, unused. Custom groups are not touched.
- It gives the User group to every account that does not have it (accounts made before the groups existed). New accounts get it at sign-up, in the same transaction.
- A database lock makes two API containers starting together take turns.

## The permission cache

`get_user_permissions(session, redis, user_id, board_id=None)` (in `apps/api/app/services/permissions.py`) returns the set of `PermissionKey`s a user has. It adds up the user's system groups and, if a `board_id` is given, their group on that board. Without a `board_id` only system groups count (admin pages). A member always has `board.view` through the Viewer group, so "no `board.view`" means "not a member and no system group that reads boards" (the 404 case).

The answer is saved in Redis (NFR-SEC-06), one hash per user: key `user_permissions:<user id>`, field `system` or a board ID, value the keys as JSON. A saved empty list is a real answer ("no permissions").

The cache is cleared **after the database change is committed** (before it, another request could save the old answer again):

| What changed | Call |
|---|---|
| A user gets or loses a group (any board) | `clear_user_permissions(redis, user_id)` |
| A board is deleted (its assignments disappear with it) | `clear_user_permissions` for every member. Read the member IDs **before** deleting the board. |
| A group gets or loses a permission | `clear_group_permissions(session, redis, group_id)` (everyone who has the group) |
| The seed ran, or we do not know exactly what changed | `clear_all_permissions(redis)` (the seed and the Super Admin command do this) |

As a safety net every key expires after 10 minutes, so a missed clear cannot give someone wrong rights for long. Every feature that changes assignments or group permissions (M3 boards, M5 members, M6 admin pages) must make the call above in its service.

## The first Super Admin

Nobody becomes a Super Admin by signing up (FR-ADM-01). Someone with access to the server runs, inside `apps/api/`:

```bash
uv run python -m scripts.create_super_admin you@example.com
```

- **New email:** the command asks for a password (typed twice, hidden) and creates an account that is already verified, with the User and Super Admin groups. The password follows the sign-up rules and is stored as an argon2 hash. `--name "..."` sets the display name (default "Super Admin").
- **Existing account:** the command only adds the Super Admin group. Its password and other details are not changed, and no password is asked.
- **Run again:** nothing changes ("already is a Super Admin").
- The password is never a command-line option, because the command line is kept in the shell history.
- It runs the seed first, so it also works on a fresh database.

The code is in `apps/api/app/services/super_admin.py` and `apps/api/scripts/create_super_admin.py`. The rule "at least one Super Admin must always exist" (FR-ADM-06) is in `apps/api/app/services/admin_users.py`.

## Worked example

| user | group | board_id |
|---|---|---|
| Hamza | Owner | B1 |
| Sara | Editor | B1 |
| Omar | Super Admin | null |

- Sara deletes a card on B1 → her groups for B1: Editor → Editor lacks `card.delete` → rejected.
- Omar deletes a card on B1 → his groups: Super Admin (null board = everywhere) → has `card.delete` → allowed.
- Sara invites someone while unverified → rejected at step 2, before any permission check.
- Omar deletes board B1 → Super Admin has `board.delete` → allowed.
- Omar removes Hamza from B1 → Hamza is the Owner, so `transfer_ownership` makes Sara (the only other member) the Owner.

## Testing

`tests/test_require_permission.py` builds a small test app with one route per permission key, and runs every built-in group against every key, on a board and on a system page. The expected results are written by hand from the tables above, not copied from the code. If a table changes, that test changes with it.

Every new endpoint adds its own test for each built-in group (Definition of Done), using the same dependency.
