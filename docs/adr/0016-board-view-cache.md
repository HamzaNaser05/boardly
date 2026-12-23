# ADR 0016: The whole board in one call, with a versioned copy in Redis

- Status: Accepted
- Date: 2026-12-23

## Context

Opening a board took four calls (board, lists, cards, members), and each one asked PostgreSQL, even when nothing had changed. NFR-PERF-04 asks for one call, served from Redis when cached.

A copy in Redis must never show an old board after a change. Deleting the copy after each change is not enough: a slow request can read the old board just before the change, and save it just after the delete. Then everybody sees the old board until the copy expires.

## Decision

`GET /boards/{board_id}/view` returns the whole board. The part that is the same for everyone is saved in Redis as JSON.

Each board has a version number in Redis, and a copy is saved under the number it was made for (`board_view:<board id>:<version>`). A request reads the number first, and the board after it. Every change raises the number after its commit, so older copies are never asked for again. They expire after 10 minutes.

- `publish_event` raises the number, because every change on a board already calls it. Comments are left out: they are not in the answer.
- A new display name is not a board event, but boards show names. Whoever changes a name calls `forget_boards_of_user`.
- The permissions of the user are never in the copy. They are checked before it is read, and added to each answer.
- If Redis fails while the copy is read or saved, the board comes from PostgreSQL.

## Consequences

The board page loads the whole board again after every change, and not only the part that changed. This is simpler, and usually only the first viewer needs PostgreSQL. The price is a bigger answer for a small change, like a new title. The four separate endpoints stay in the API.

One place raises the number for all board events, so a new event cannot forget it. A new field in the answer that changes without a board event must raise the number too.

The version numbers never expire: if one started again at 0, it could reach the number of an old copy. This leaves one very small key per changed board, also after the board is deleted.

If raising the number fails (Redis was down at that moment), people can see an old board for up to 10 minutes.

The permission check still needs Redis, so the API as a whole does not work without it.
