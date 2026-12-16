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

Steps 3–5 are one FastAPI dependency, e.g. `require_permission("card.delete")`. The user's permission set per board is cached in Redis and cleared when their assignments or a group's permissions change.

Extra rules that depend on the target user stay in the service layer:
- Only a Super Admin can remove or demote the Owner. Board members cannot.
- Only the Owner or a Super Admin can add, demote or remove Admins.
- Admins cannot remove other Admins.
- An invitation can offer Admin, Editor or Viewer, never Owner.
- An assignment's group scope must match its `board_id` (board group → board set, system group → no board).

**Changing the Owner.** The Owner is stored in `boards.owner_id` and as an Owner assignment. Only `transfer_ownership` changes it, updating both in one transaction. When a Super Admin removes the Owner, or the Owner's account is deleted, ownership passes to the longest-standing Admin, then Editor, then Viewer. If nobody is left, the board is deleted (FR-BRD-06).

"Is this user an admin outside any board?" → look for their assignments with `board_id` null whose group has scope `system`.

## Built-in groups

### System

| Group | Allows |
|---|---|
| Super Admin | Every permission on every board, user and group. Assigns and removes groups for users. The first one is created by a seed command. |
| Auditor | Read any board, user, group and the activity log (`activity.read`); nothing else. |
| User | Create boards, manage own account. Given to every new account. |

All three are built-in: the seed creates them and they cannot be deleted. A Super Admin can create more (custom) system groups.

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

One parametrized test runs every built-in group against every endpoint and checks the expected status. If this table changes, that test changes with it.
