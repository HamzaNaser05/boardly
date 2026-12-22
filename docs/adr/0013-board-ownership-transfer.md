# ADR 0013: Automatic board ownership transfer

- Status: Accepted
- Date: 2026-12-16

## Context

A Super Admin can delete users and remove the Owner from a board. A board must always have exactly one Owner. The Owner is stored in two places, `boards.owner_id` and an Owner row in `user_group_assignments`, and the two can disagree if only one is changed.

## Decision

When the Owner is removed from a board or their account is deleted, ownership passes to the longest-standing Admin. If there is no Admin it passes to the longest-standing Editor, then Viewer. "Longest-standing" means the earliest `user_group_assignments.created_at`. If the board has no other members, it is deleted.

Only one service function, `transfer_ownership`, changes the Owner. It updates `boards.owner_id` and the assignments in one database transaction. After the commit, `member.role_changed` is published for the new Owner.

A deactivated account cannot log in to manage the board, so it is chosen last, whatever its role. A board is not deleted while any member is left.

A Super Admin can also demote the Owner. The same function passes the board on, and the old Owner stays with the new role. If nobody else is on the board, demoting is refused (409): the board would have no Owner, and a demotion should not delete a board.

Transferring ownership by hand stays out of scope.

## Consequences

Boards never lose their Owner, and the two places that store the Owner always agree. Deleting a user must run this for each board they own before the user row is removed.
