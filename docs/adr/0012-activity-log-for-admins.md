# ADR 0012: Activity log records board changes and permission-group changes

- Status: Accepted
- Date: 2026-12-16

## Context

The activity log was a stretch goal and only held board events, so `activity_log.board_id` was required. FR-ADM-08 also asks to record who changed groups and assignments. Those changes belong to no board, so they had nowhere to go. Hamza wants an admin page that shows all activity.

## Decision

- Make `activity_log.board_id` nullable. It is null for admin events.
- Add admin events to the events enum: `group.created`, `group.updated`, `group.deleted`, `group.assigned`, `group.unassigned`. They are saved only, never sent live. (Later in M6: also `user.updated`, `user.deactivated`, `user.activated` and `user.deleted`, for what admins do with accounts.)
- Rename the enum from `board_event` to `activity_event`, because it now holds more than board events.
- Save every board event (except presence) and every admin event in `activity_log`.
- Add an admin activity page (FR-ADM-09), open to groups with the `activity.read` permission: Super Admin and Auditor.

## Consequences

One table and one page show everything that happened, and FR-ADM-08 is covered. The activity log is no longer a stretch goal. Every service that changes a board or a group also writes a log row, in the same transaction as the change.

## Update (2026-12-23, when the table was built)

- `board_id` is not a foreign key, so the rows stay after the board is deleted. The row that says who deleted a board is the one an admin needs most.
- The log saves no text of comments and no names or emails of people, only IDs. A deleted comment or account must not live on in the log.
- The row is written before the commit (`log_activity`), and the live event is sent after it (`publish_event`). So a change that cannot be logged is not saved.
