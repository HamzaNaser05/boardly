# API conventions

Rules every endpoint follows. The code lives in `apps/api/app/core/`.

## URLs

- Every feature endpoint starts with `/api/v1`. The health checks (`/health/live`, `/health/ready`) do not: they are for Docker and load balancers.
- Resources are plural nouns, e.g. `/api/v1/boards/{board_id}`.
- **Exception:** auth endpoints are actions, grouped under `/api/v1/auth/`: `sign-up`, `login`, `refresh`, `logout`, `send-verification-email` and `verify-email`.
- Public endpoints (no access token needed): the health checks, `sign-up`, `login`, `refresh`, `logout` (`refresh` and `logout` use the refresh token cookie instead) and `verify-email` (the link may open in another browser). `send-verification-email` needs a logged-in user. Every other endpoint needs a logged-in user.

## Authentication

Two tokens (NFR-SEC-02, NFR-SEC-03):

| Token | Lifetime | Where it lives | Used for |
|---|---|---|---|
| Access token (JWT) | 15 minutes | The frontend's memory | Every request: `Authorization: Bearer <access_token>` |
| Refresh token (random text) | 7 days | Cookie `refresh_token` | Only `POST /api/v1/auth/refresh` and `/logout` |

The cookie is `HttpOnly` (page scripts cannot read it), `Secure` (HTTPS only; browsers also allow `http://localhost`), `SameSite=Lax` and `Path=/api/v1/auth` (sent only to the auth endpoints). The database stores only the SHA-256 hash of each refresh token, in `refresh_tokens`.

| Endpoint | What it does | Answers |
|---|---|---|
| `POST /api/v1/auth/login` | Checks email and password. | 200 with the access token, and sets the cookie. 401 `invalid_credentials`, 403 `account_disabled`. 429 `too_many_requests` (see "Rate limits"). |
| `POST /api/v1/auth/refresh` | Swaps the cookie's refresh token for a new access token and a new refresh token (rotation: each refresh token works once). | 200 with the access token, and a new cookie. 401 `unauthorized` if the cookie is missing, unknown, expired or already used. 403 `account_disabled`. |
| `POST /api/v1/auth/logout` | Revokes the cookie's refresh token and deletes the cookie. | Always 204, also with no cookie or an already revoked one, so it is safe to call twice. |

- **Reuse alarm:** if a refresh token that was already used comes back, someone may have stolen it. All of that user's refresh tokens are revoked (every device must log in again), a warning is logged with the user ID (never the token), and the answer is 401.
- Two refreshes with the same token at the same moment: the second waits for the first (the row is locked with `SELECT ... FOR UPDATE`), then sees the token already used and sets off the reuse alarm. The frontend must therefore send only one refresh at a time.
### Rate limits (NFR-SEC-04, NFR-SEC-11)

| Action | At most | Counted by |
|---|---|---|
| Log-in | 5 per minute | IP address, and separately email |
| Sign-up | 5 per minute | IP address, and separately email |
| Sending invitations | 20 per hour | The user who sends them |

- **Two counters, because each stops what the other misses:** by email, many computers cannot guess the password of one account. By IP address, one computer cannot try one password on many accounts.
- **How it counts:** each attempt adds 1 to a counter in Redis, which Redis deletes when its time is over. The time starts with the first attempt, and more attempts do not make the wait longer. Known limit of this simple way: 5 attempts at the end of one minute and 5 at the start of the next are allowed.
- **Every attempt counts,** also a correct log-in. An invitation counts only when an email is about to be sent, so a 409 costs nothing, but a mail server that fails does.
- **The answer** is 429 `too_many_requests`, with the seconds to wait in the `Retry-After` header and a readable message. The password is not checked.
- **The IP address is counted first.** When it is refused, the email is not counted, so a blocked computer cannot use up the attempts of somebody else's email.
- **The visitor's real address:** the API is behind a proxy (Vite while developing, nginx in Docker), which adds the address in `X-Forwarded-For`. uvicorn believes this header only from a proxy it trusts (`FORWARDED_ALLOW_IPS`, by default this computer), so a visitor cannot invent an address. In Docker the proxy is nginx, and the API believes every sender, because only nginx can reach it (ADR 0017).
- **If Redis is down,** the attempt is allowed and the error is logged (`rate limit not checked`). Otherwise a problem with Redis would lock everybody out.
- **Known:** people behind one shared address share its attempts. Somebody who knows your email can block its log-in for as long as they keep trying; people who are already logged in are not affected.

### Email verification (FR-AUTH-08, FR-AUTH-09, FR-AUTH-11)

| Endpoint | What it does | Answers |
|---|---|---|
| `POST /api/v1/auth/send-verification-email` | Emails the logged-in user a single-use link, valid for 24 hours. No body. | 204. 409 `already_verified`. 429 `too_many_requests` if asked less than a minute ago. 503 `email_unavailable` if the mail server fails (the user can try again at once). |
| `POST /api/v1/auth/verify-email` | Body `{"token": "..."}`, the token from the link. Marks the account verified and records `verified_at`. | 204. 400 `invalid_token` if the token is wrong, expired or already used. |

- The link is `<FRONTEND_URL>/verify-email?token=<token>`. The frontend page reads the token and calls `verify-email`.
- The token is random. Redis keeps only its SHA-256 hash as the key (value: the user ID) for 24 hours. The link works once, even if two requests use it at the same moment (`GETDEL`). If the user asks for a new email, older unused links keep working until they expire.
- Email is sent over SMTP (ADR 0014). Mailpit is the default: read the emails at http://localhost:8025.
- The email has an HTML version (button, the app name, when it was sent and when the link expires) and a plain-text version. Times are shown in UTC for now. All user text in the HTML is escaped, and the HTML loads nothing from the internet. The template is `app/core/email_templates.py`.

### Access token rules

- Missing, invalid or expired access token: 401 `unauthorized`, with the header `WWW-Authenticate: Bearer`.
- The user is loaded on every request, so a deleted account gets 401 and a deactivated one gets 403 `account_disabled` at once, even with an unexpired token.
- In the backend, protect an endpoint by adding a `user: CurrentUserDep` parameter (`app/core/dependencies.py`).

## Users and settings (FR-AUTH-12, FR-SET-01 to FR-SET-03)

These endpoints work on the logged-in user (from the access token), so there is no user ID in the URL.

| Endpoint | What it does | Answers |
|---|---|---|
| `GET /api/v1/users/me` | The logged-in user, with `permissions`: the keys from their system groups. What they may do on a board is in the answer of that board. | 200. |
| `PATCH /api/v1/users/me` | Body `{"display_name": "..."}`. Changes the display name (1 to 100 characters, spaces at both ends are removed). Nothing else can be changed here. | 200 with the user, in the same shape as `GET`. 422 `validation_error`. |
| `GET /api/v1/users/me/settings` | The settings, with the default for every key the user never set. | 200. |
| `PATCH /api/v1/users/me/settings` | Changes only the keys in the body. The other keys keep their value. | 200 with all the settings. 422 `validation_error` for an unknown key or an invalid value (nothing is saved). |

| Setting | Allowed values | Default |
|---|---|---|
| `theme` | `light`, `dark`, `system` | `system` |
| `time_zone` | a time zone name, e.g. `Asia/Amman` | `UTC` |
| `date_format` | `DD/MM/YYYY`, `MM/DD/YYYY`, `YYYY-MM-DD` | `DD/MM/YYYY` |
| `dashboard_sort` | `last_activity`, `name`, `created` | `last_activity` |

- Only the keys a user changed are stored in `users.settings`. The defaults are applied when reading, so a new default reaches every user who never set that key.
- `time_zone` and `date_format` are for the app screens only. Emails never read them: they always use UTC and month-name dates like "Dec 19, 2026".
- The schema allows only these four keys and short values, so the stored JSON is always far below the 16 KB limit (NFR-SEC-07).

## Boards (FR-BRD-01 to FR-BRD-05)

Every endpoint needs a valid access token (401 otherwise).

| Endpoint | What it does | Answers |
|---|---|---|
| `POST /api/v1/boards` | Body `{"title": "...", "description": "..."}`. Title: 1 to 200 characters. Description: optional, up to 2000. Spaces at both ends are removed, and an empty description is stored as none. The creator becomes the Owner. Needs `board.create`. | 201 with the board. 403 `forbidden` without the permission (an Auditor). 422 `validation_error` (also for any other field, such as `owner_id`: the client cannot choose the owner). |
| `GET /api/v1/boards` | The dashboard: the boards the user owns or is a member of, each with `role` (`owner`, `admin`, `editor` or `viewer`). The most recently changed board comes first. No permission key: it only lists the user's own boards. A Super Admin or Auditor does not get every board here. | 200 with a list (empty if none). |
| `GET /api/v1/boards/{board_id}` | One board, with `permissions`: the sorted list of permission keys the logged-in user has on it (their system groups plus their group on this board). The web app uses it to hide buttons. Needs `board.view` on that board. | 200. 404 `not_found` if the user cannot see the board (not a member, no system group that reads boards) **and** if the board does not exist: both look the same. 422 if the ID is not a UUID. |
| `GET /api/v1/boards/{board_id}/view` | The whole board in one call (NFR-PERF-04): `{"board", "lists", "cards", "members"}`, each exactly like the answer of its own endpoint. Comments and invitations are not in it. Needs `board.view` on that board. | 200. 404 and 422 as above. |
| `PATCH /api/v1/boards/{board_id}` | Body `{"title": "...", "description": "..."}`: send only what should change, at least one field. Same limits as create. `"description": null` (or only spaces) removes the description. `"title": null` is refused. Needs `board.update` (Owner, Admin, Super Admin). | 200 with the board. 403 `forbidden` for a member without the permission (Editor, Viewer) or for an Auditor. 404 `not_found` as for reading a board. 422 `validation_error` (empty body, empty title, unknown field). |
| `DELETE /api/v1/boards/{board_id}` | Deletes the board and, with it, everyone's group on it, its lists and its cards. Needs `board.delete` (Owner, Super Admin). The "are you sure?" step is in the web app: the API deletes at once. Its invitations and the comments on its cards go too. | 204 with no body. 403 `forbidden` for an Admin, Editor, Viewer or Auditor. 404 `not_found` as for reading a board. |

- The board and its Owner assignment are saved in one commit (`boards.owner_id` and the Owner group always agree).
- Board answers have `id`, `owner_id`, `title`, `description`, `created_at` and `updated_at`.
- Editing and deleting a board publish a live event (see "Live events" below).
- **The copy in Redis (ADR 0016):** the first request for `/view` saves the board in Redis, and the next ones get that copy, whoever asks. Every change on the board raises its version number, so an old copy is never used. The permissions are not in the copy: they are checked first, and added for each user.
- **For new code:** `publish_event` raises the version. A change that `/view` shows but that has no board event must raise it too, like a new display name does (`forget_boards_of_user`).

## Board members (FR-CRD-06, FR-BRD-05, FR-BRD-06, FR-COL-08 to FR-COL-10)

| Endpoint | What it does | Answers |
|---|---|---|
| `GET /api/v1/boards/{board_id}/members` | The members of the board, so the card modal can show who can be assigned. Each one has `id`, `display_name` and `role` (`owner`, `admin`, `editor` or `viewer`), never the email. The Owner comes first, then Admins, Editors and Viewers, sorted by name inside each role. Needs `board.view`. | 200 with a list. 401 without a valid access token. 404 `not_found` if the user cannot see the board, **and** if the board does not exist. |
| `PATCH /api/v1/boards/{board_id}/members/{user_id}` | Body `{"role": "viewer"}`. Role: `admin`, `editor` or `viewer`, never `owner`. Needs `member.manage` (Owner, Admin, Super Admin). Making someone Admin, or changing an Admin, also needs `member.manage_admins` (Owner, Super Admin). Only a Super Admin can change the Owner. | 200 with the member. 403 `forbidden` without the permission. 409 `conflict` if the member is the Owner and nobody else is on the board. 404 `not_found` as above, **and** if the user is not a member or does not exist. 422 `validation_error`. |
| `DELETE /api/v1/boards/{board_id}/members/{user_id}` | Removes the member and unassigns them from every card of this board. Same permissions as changing a role. **If the Owner is removed and nobody else is on the board, the board is deleted.** The "are you sure?" step is in the web app. | 204 with no body. 403 and 404 as for changing a role. |
| `DELETE /api/v1/boards/{board_id}/members/me` | The logged-in user leaves the board. Every member can, except the Owner. Needs `board.view`. | 204 with no body. 403 `forbidden` for the Owner. 404 `not_found` as above, **and** if the user can see the board but is not a member (a Super Admin or an Auditor). |

- A member is a user who has a group on this board. A Super Admin or an Auditor can read the list, but is not in it unless they also have a group on the board.
- **Removing or demoting the Owner (FR-BRD-06, ADR 0013):** only a Super Admin can. In the same transaction, the board passes to the Admin who has been on it the longest, then Editor, then Viewer. Deactivated accounts come last, whatever their role. The API recognises a Super Admin by asking for `member.manage_admins` system-wide: the Owner has that permission only on their own board.
- **Events when the Owner changes:** `member.role_changed` for the new Owner, then `member.removed` or `member.role_changed` for the old one. If the board is deleted: only `board.deleted`.
- Setting the role a member already has answers 200, but changes nothing and publishes nothing.
- **At the same moment:** every change locks the membership row, so the role that is checked is still the role when it changes. Assigning someone to a card takes a weaker lock on the same row, so a person who is being removed cannot end up assigned. Before choosing a new Owner, the board and all its memberships are locked, so nobody can join, leave or change role at that moment.
- A change publishes `member.role_changed` or `member.removed` (also when someone leaves).

## Invitations (FR-COL-01 to FR-COL-07, FR-AUTH-10)

Every endpoint needs a valid access token (401 otherwise). Sending, listing and revoking need `member.manage` on the board (Owner, Admin, Super Admin). Offering the Admin role, or revoking an invitation that offers it, also needs `member.manage_admins` (Owner, Super Admin).

| Endpoint | What it does | Answers |
|---|---|---|
| `POST /api/v1/boards/{board_id}/invitations` | Body `{"email": "...", "role": "editor"}`. Role: `admin`, `editor` or `viewer`, never `owner`. Emails the person a single-use link, valid for 7 days. | 201 with the invitation. 403 `email_not_verified` if the sender has not verified their email. 403 `forbidden` without the permission. 404 `not_found` if the user cannot see the board, **and** if the board does not exist. 409 `conflict` if the person is already a member or already has a pending invitation (the message says which). 422 `validation_error`. 429 `too_many_requests` after 20 invitations in an hour. 503 `email_unavailable` if the email cannot be sent: nothing is saved, so the user can try again at once. |
| `GET /api/v1/boards/{board_id}/invitations` | The pending invitations, the newest first. Expired ones are included, with `is_expired: true`. | 200 with a list (empty if none). 403 `forbidden`, 404 `not_found` as above. |
| `DELETE /api/v1/boards/{board_id}/invitations/{invitation_id}` | Revokes a pending invitation (also an expired one): its link stops working. | 204 with no body. 403 `forbidden`. 404 `not_found` as above, **and** if the invitation does not exist, belongs to another board, or was already accepted or revoked. |
| `POST /api/v1/invitations/accept` | Body `{"token": "..."}`, the token from the link. The logged-in user joins the board with the offered role. | 200 with `board_id` and `role`. 400 `invalid_token` if the link is wrong, expired, revoked or already used (one answer for all). 403 `email_not_verified`. 403 `wrong_account` if the invitation was sent to another email address. 409 `conflict` if the user is already a member. 422 `validation_error`. |

- Invitation answers have `id`, `email`, `role`, `invited_by_name` (`null` if that user was deleted), `sent_at`, `expires_at` and `is_expired`. They never have the token or the link: only the owner of the inbox gets it.
- The link is `<FRONTEND_URL>/accept-invitation?token=<token>`. The database keeps only the SHA-256 hash of the token (NFR-SEC-10).
- A verified email is checked before the permission, so an unverified user gets the same 403 for every board ID, real or not.
- **Order of sending:** the row is added, the email is sent, and only then is the row committed. If the email fails, the row is undone. The cost is a database transaction that stays open while the mail server answers. In the rare case that the commit fails after the email was sent, the link in that email does not work.
- Two invitations for the same person at the same moment: the database allows one pending invitation per board and email, so the second gets the same 409.
- Inviting and revoking publish no live event. Board viewers get `member.added` when someone accepts.
- **Accepting has no board ID in the URL and no permission key:** the user only has the token, and is not a member yet. The token together with a verified account that has the invited email is what lets them join. The email is checked because an invitation can be forwarded.
- **A refused accept changes nothing,** so the link still works: a new user can sign up, verify, and open it again.
- **Accepting twice, or accepting while someone revokes, at the same moment:** both lock the invitation row, so the second waits and then finds that it is not pending any more.
- An invitation keeps working if the person who sent it leaves the board or loses their role. An Admin can still revoke it.
- A user can send 20 invitations in an hour, on all boards together (see "Rate limits").

## Lists (FR-LST-01 to FR-LST-04, FR-BRD-05)

Lists live under their board, so the board ID in the URL is what the permission check uses. Every endpoint needs a valid access token (401 otherwise).

| Endpoint | What it does | Answers |
|---|---|---|
| `POST /api/v1/boards/{board_id}/lists` | Body `{"title": "..."}`. Title: 1 to 200 characters, spaces at both ends removed. The server puts the list at the end of the board: a client never sends a position. Needs `list.create` (Owner, Admin, Editor, Super Admin). | 201 with the list. 403 `forbidden` for a Viewer or an Auditor. 404 `not_found` if the user cannot see the board, **and** if the board does not exist. 422 `validation_error` (empty title, too long, unknown field such as `position` or `board_id`). |
| `GET /api/v1/boards/{board_id}/lists` | The lists of the board, in order. Needs `board.view`. | 200 with a list (empty if the board has none). 404 `not_found` as above. |
| `PATCH /api/v1/boards/{board_id}/lists/{list_id}` | Body `{"title": "..."}`. Same rules as when adding a list. Only the title can change: the position is not accepted. Needs `list.update` (Owner, Admin, Editor, Super Admin). | 200 with the list. 403 `forbidden` for a Viewer or an Auditor. 404 `not_found` if the user cannot see the board, **and** if the list does not exist, **and** if the list belongs to another board. 422 `validation_error` (empty title, too long, unknown field). |
| `POST /api/v1/boards/{board_id}/lists/{list_id}/move` | Reorders the lists (FR-LST-04). Body `{"after_list_id": "..."}`: the list it goes right after, or `null` for the first place. The field is required. Needs `list.update` (Owner, Admin, Editor, Super Admin). | 200 with the list. 403 `forbidden` for a Viewer or an Auditor. 404 `not_found` as above. **409 `conflict`** if `after_list_id` is not another list of this board (for example, it was just deleted): nothing moves, and the client reloads the board. 422 `validation_error` (field missing, not a UUID, unknown field such as `position`). |
| `DELETE /api/v1/boards/{board_id}/lists/{list_id}` | Deletes the list. Needs `list.delete` (Owner, Admin, Super Admin). The "are you sure?" step is in the web app: the API deletes at once. The cards of the list are deleted with it by the database. | 204 with no body. 403 `forbidden` for an Editor, Viewer or Auditor. 404 `not_found` as above. |

- List answers have `id`, `board_id`, `title`, `created_at` and `updated_at`. The position is not sent: the lists already come in order.
- A new list gets the highest position on the board plus 1024, so there is room to drop a list between two others later.
- **Moving:** the client only says which list the moved one goes after. The server finds the next one and takes the position in the middle. If the two are too close (less than 0.001 apart), the server first numbers the lists of the board again (1024, 2048, ...), in the same transaction. Moves of lists on one board wait for each other (a lock on the board row), so two of them never choose the same position. See ADR 0006.
- The list must belong to the board in the URL. A list of another board gets the same 404 as a list that does not exist.
- Every change publishes a live event: `list.created`, `list.updated`, `list.moved` or `list.deleted`.

## Cards (FR-CRD-01 to FR-CRD-08, FR-RT-01, FR-BRD-05)

Cards live under their board, so the board ID in the URL is what the permission check uses. Every endpoint needs a valid access token (401 otherwise).

| Endpoint | What it does | Answers |
|---|---|---|
| `POST /api/v1/boards/{board_id}/lists/{list_id}/cards` | Body `{"title": "..."}`. Title: 1 to 200 characters, spaces at both ends removed. The server puts the card at the end of the list and copies the board from the list: a client never sends a position, a board or a version. Needs `card.create` (Owner, Admin, Editor, Super Admin). | 201 with the card. 403 `forbidden` for a Viewer or an Auditor. 404 `not_found` if the user cannot see the board, **and** if the board or the list does not exist, **and** if the list belongs to another board. 422 `validation_error` (empty title, too long, unknown field such as `position`, `board_id` or `description`). |
| `GET /api/v1/boards/{board_id}/cards` | All the cards of the board, from every list, in order. Each card has its `list_id`, so the client groups them by list. Needs `board.view`. | 200 with a list (empty if the board has no cards). 404 `not_found` as above. |
| `GET /api/v1/boards/{board_id}/cards/{card_id}` | One card, for the card modal (FR-CRD-03). Needs `board.view`. | 200. 404 `not_found` if the user cannot see the board, **and** if the card does not exist, **and** if the card belongs to another board. 422 if an ID is not a UUID. |
| `PATCH /api/v1/boards/{board_id}/cards/{card_id}` | Body `{"version": 1, "title": "...", "description": "...", "due_date": "2027-01-15"}`. `version` is required: the version the client saw. Send only the other fields that should change, at least one. Title: 1 to 200 characters. Description: up to 10,000 characters; `null` (or only spaces) removes it. Due date: a date with no time; `null` clears it. `"title": null` is refused. The list, the board and the position cannot be changed here. Needs `card.update` (Owner, Admin, Editor, Super Admin). | 200 with the card and its new `version`. 403 `forbidden` for a Viewer or an Auditor. 404 `not_found` as for reading a card. **409 `conflict`** if the card changed since the client read it (the version no longer matches): nothing is saved and `details` is `{"current_version": N}`, so the client reloads the card. 422 `validation_error` (no `version`, nothing to change, empty or too long title, a bad date, an unknown field such as `position` or `list_id`). |
| `POST /api/v1/boards/{board_id}/cards/{card_id}/move` | Moves the card in its list or to another list of the same board (FR-RT-01). Body `{"version": 1, "list_id": "...", "after_card_id": "..."}`: the version the client saw, the list it goes to, and the card it goes right after, or `null` for the first place. All three are required. Needs `card.update` (Owner, Admin, Editor, Super Admin). | 200 with the card and its new `version`. 403 `forbidden` for a Viewer or an Auditor (FR-RT-06). 404 `not_found` as for reading a card, **and** if the list does not exist or belongs to another board. **409 `conflict`** if the version is stale (`details` is `{"current_version": N}`), or if `after_card_id` is not another card of that list: nothing moves, and the client reloads the board. 422 `validation_error` (field missing, not a UUID, unknown field such as `position`). |
| `DELETE /api/v1/boards/{board_id}/cards/{card_id}` | Deletes the card. Needs `card.delete` (Owner, Admin, Super Admin). The "are you sure?" step is in the web app: the API deletes at once, and it does not check a version. | 204 with no body. 403 `forbidden` for an Editor, Viewer or Auditor. 404 `not_found` as for reading a card. |
| `PUT /api/v1/boards/{board_id}/cards/{card_id}/assignees/{user_id}` | Assigns a board member to the card (FR-CRD-06). No body. Repeating it changes nothing. Any member can be assigned, even a Viewer. Needs `card.update` (Owner, Admin, Editor, Super Admin). | 200 with the card. 403 `forbidden` for a Viewer or an Auditor. 404 `not_found` as for reading a card, **and** if the user is not a member of the board or does not exist (both look the same). A Super Admin with no group on the board is not a member. |
| `DELETE /api/v1/boards/{board_id}/cards/{card_id}/assignees/{user_id}` | Removes the user from the card. Needs `card.update`. | 204 with no body, also if the user was not assigned. 403 and 404 as for reading and editing a card. |

- Card answers have `id`, `list_id`, `board_id`, `title`, `description`, `due_date`, `version`, `assignees`, `created_at` and `updated_at`. The position is not sent: the cards already come in order.
- `assignees` is a list of `{"id", "display_name"}`, sorted by name, and empty if nobody is assigned. It never contains emails. Assigning and unassigning do not change `version`: they cannot overwrite somebody's edit.
- `version` starts at 1 and goes up by 1 on every edit (`PATCH`) and every move. Both must send the version the client saw. The database checks it and writes in one step (`UPDATE ... WHERE version = ...`), so when two people save at the same moment only one wins and the other gets 409 (FR-CRD-08). The permission is checked first, so a Viewer gets 403, never 409.
- A new card gets the highest position in its list plus 1024, as for lists.
- **Moving** works as for lists, inside the list the card goes to; the lock is on that list. Numbering cards again does not change their `version` or `updated_at`, so it never refuses an edit somebody has open.
- Every change publishes a live event: `card.created`, `card.updated` (also for assigning), `card.moved` or `card.deleted`.

## Comments (FR-CMT-01 to FR-CMT-04)

Comments live under their card. Every endpoint needs a valid access token (401 otherwise). In the table, "404 as for reading" means: the user cannot see the board, or the card does not exist, or it belongs to another board.

| Endpoint | What it does | Answers |
|---|---|---|
| `POST /api/v1/boards/{board_id}/cards/{card_id}/comments` | Body `{"body": "..."}`. 1 to 5,000 characters, spaces at both ends removed. The author is the logged-in user: a client never sends one. Needs `comment.create` (Owner, Admin, Editor, Super Admin). | 201 with the comment. 403 `forbidden` for a Viewer or an Auditor. 404 `not_found` as for reading. 422 `validation_error` (empty, too long, unknown field such as `author_id`). |
| `GET /api/v1/boards/{board_id}/cards/{card_id}/comments` | The newest 20 comments, newest first. With `?before={comment_id}`: the next 20, older than that comment. Needs `board.view`. | 200 with `{"comments": [...], "has_more": true}`. 404 `not_found` as above, **and** if the `before` comment is not on this card (for example, it was just deleted): the client loads the comments again from the start. 422 if `before` is not a UUID. |
| `PATCH /api/v1/boards/{board_id}/cards/{card_id}/comments/{comment_id}` | Body `{"body": "..."}`, same rules as when adding. Only the author can, and they still need `comment.update_own` (Owner, Admin, Editor, Super Admin). | 200 with the comment and its `edited_at`. 403 `forbidden` for a Viewer or an Auditor, **and** for everyone who is not the author, also a Super Admin. 404 `not_found` as for reading, **and** if the comment does not exist or is on another card. 422 as when adding. |
| `DELETE /api/v1/boards/{board_id}/cards/{card_id}/comments/{comment_id}` | Deletes the comment. The author needs `comment.delete_own` (Owner, Admin, Editor, Super Admin). Anyone else needs `comment.delete_any` (Owner, Admin, Super Admin). | 204 with no body. 403 `forbidden` for a Viewer or an Auditor, and for an Editor who is not the author. 404 `not_found` as for editing. |

- Comment answers have `id`, `card_id`, `author`, `body`, `created_at` and `edited_at`. `author` is `{"id", "display_name"}`, never the email, and `null` if that account was deleted. `edited_at` is `null` until the first edit.
- **Why `before` and not a page number:** a new comment pushes the others down, so page 2 would show one of them again. "Older than this comment" always means the same thing.
- There is no `version`, as cards have: only one person can edit a comment, so nobody overwrites somebody else.
- The comments of someone who left the board stay, with their name.
- Every change publishes a live event: `comment.created`, `comment.updated` or `comment.deleted`. Each one has the `card_id`.

## Permission groups (FR-ADM-03, FR-ADM-06, FR-ADM-08)

Admin endpoints. They are not about one board, so only system groups count, and a missing permission gives 403 `forbidden` (never 404). Every endpoint needs a valid access token (401 otherwise). Of the built-in groups, a Super Admin can use all of them, and an Auditor only the two that read.

| Endpoint | What it does | Answers |
|---|---|---|
| `GET /api/v1/admin/permissions` | Every permission as `{"key", "description"}`, to choose from. Needs `group.view`. | 200 with a list. |
| `GET /api/v1/admin/groups` | Every group, built-in and custom. System groups come first, and built-in ones before custom ones. Needs `group.view`. | 200 with a list. |
| `POST /api/v1/admin/groups` | Body `{"name": "...", "permissions": ["user.view", ...]}`. Name: 1 to 100 characters, spaces at both ends removed. At least one permission. Makes a custom system group. Needs `group.create`. | 201 with the group. 403 `forbidden` if the user does not have one of the permissions (see below). 409 `conflict` if a group has this name, in any upper/lower case. 422 `validation_error` (also for an unknown permission, or another field such as `scope`). |
| `PATCH /api/v1/admin/groups/{group_id}` | Same body: send only what should change, at least one field. `permissions` is the whole new list, not what to add. Needs `group.update`. | 200 with the group. 403 `forbidden` for a built-in group, **and** for adding a permission the user does not have. 404 `not_found` if the group does not exist. 409 and 422 as when creating. |
| `DELETE /api/v1/admin/groups/{group_id}` | Deletes a custom group. Needs `group.delete`. | 204 with no body. 403 `forbidden` for a built-in group. 404 `not_found` if it does not exist. 409 `conflict` while somebody still has the group. |

- Group answers have `id`, `name`, `scope` (`system` or `board`), `is_builtin` and `permissions`. A custom group is always a `system` group: it counts on every board.
- **You can only give what you have.** Creating a group, or adding a permission to one, needs that permission yourself, system-wide. The 403 has `details`: `{"missing_permissions": ["user.delete"]}`. See `docs/permissions.md`.
- New permissions count at once for everyone who has the group. Sending the values a group already has answers 200 and changes nothing.
- Changes are saved in the activity log as `group.created`, `group.updated` and `group.deleted`, and are never sent live.

## Users and their groups (FR-ADM-02, FR-ADM-04, FR-ADM-06 to FR-ADM-08)

Admin endpoints, like the ones above: only system groups count, and a missing permission gives 403 `forbidden`. A Super Admin can use all of them, an Auditor only the list.

| Endpoint | What it does | Answers |
|---|---|---|
| `GET /api/v1/admin/users` | The newest 20 accounts, newest first. With `?search=...` (up to 100 characters): only users with this text in their name or email, in any upper/lower case. With `?group_id={group_id}`: only users who have this system group (nobody for a role on a board, or for a group that does not exist). With `?before={user_id}`: the next 20, older than that account. Needs `user.view`. | 200 with `{"users": [...], "has_more": true}`. 404 `not_found` if the `before` user does not exist (for example, just deleted). 422 `validation_error`. |
| `PATCH /api/v1/admin/users/{user_id}` | Body `{"display_name": "..."}`, same rules as for your own name. An email or a password is refused: with one of those, an admin could take over the account. Needs `user.update`. | 200 with the user. 403 `forbidden` if the user has a permission you do not have. 404 `not_found`. 422 `validation_error`. |
| `POST /api/v1/admin/users/{user_id}/deactivate` | Blocks the account, no body. Nothing is deleted. Needs `user.delete`. | 200 with the user. 403 `forbidden` as above, **and** for your own account. 404 `not_found`. 409 `conflict` for the last active Super Admin. |
| `POST /api/v1/admin/users/{user_id}/activate` | Lets the account in again, no body. Needs `user.delete`. | 200 with the user. 403 and 404 as for `PATCH`. |
| `DELETE /api/v1/admin/users/{user_id}` | Deletes the account for ever (see below). The "are you sure?" step is in the web app: the API deletes at once. Needs `user.delete`. | 204 with no body. 403, 404 and 409 as for deactivating. |
| `PUT /api/v1/admin/users/{user_id}/groups/{group_id}` | Gives the user a system group, no body. A group they already have changes nothing. Needs `group.assign`. | 204 with no body. 403 `forbidden` if the group has a permission you do not have. 404 `not_found` if the user or the group does not exist, **and** for a board group (Owner, Admin, Editor, Viewer): those are given on a board. |
| `DELETE /api/v1/admin/users/{user_id}/groups/{group_id}` | Takes the group away. Needs `group.assign`. | 204 with no body. 403 `forbidden` as above, **and** for the User group: every account keeps it. 404 `not_found` as above, **and** if the user does not have the group. 409 `conflict` for the last active Super Admin. |

- Each user has `id`, `email`, `display_name`, `is_verified`, `is_active`, `created_at` and `groups` (system groups only, each with `id`, `name` and `is_builtin`).
- **You can only give or take away what you have** (see `docs/permissions.md`). The 403 has `details` with `missing_permissions`, like when changing a group.
- **A deactivated user** gets 403 `account_disabled` on the next request and at log-in, and an open board disconnects within about 25 seconds. Their refresh tokens are revoked, so after `activate` they log in again. Their boards, cards, comments and groups stay, and they still own their boards.
- **What deleting an account does (FR-BRD-06, ADR 0013):** a board the user owns passes to another member, like when the Owner is removed, **or is deleted if nobody else is on it**. They leave every other board, and are unassigned from their cards. Their comments and their rows in the activity log stay, without a name. Everything is saved in one commit, so an account is never half deleted.
- **Events when an account is deleted**, after the commit: for each board, `member.removed` (after `member.role_changed` for the new Owner, if there is one), or only `board.deleted`. The activity log has the same rows, and `user.deleted`.
- Deactivating or activating twice, or sending the name the user already has, answers 200 and changes nothing.
- A change counts at once, and is saved in the activity log as `group.assigned`, `group.unassigned`, `user.updated`, `user.deactivated`, `user.activated` or `user.deleted`. These are never sent live.
- **At the same moment:** giving or taking a group locks that group, and deactivating or deleting locks the Super Admin group. So two Super Admins who remove, deactivate or delete each other take turns, and the second one is refused.

## Admin: every board (FR-ADM-10)

| Endpoint | What it does | Answers |
|---|---|---|
| `GET /api/v1/admin/boards` | The newest 20 boards of everyone, newest first. With `?search=...` (up to 100 characters): only boards with this text in their title or in the name of their Owner, in any upper/lower case. With `?before={board_id}`: the next 20, older than that board. Needs `board.view` from a **system** group. | 200 with `{"boards": [...], "has_more": true}`. 403 `forbidden`, also for a member of a board. 404 `not_found` if the `before` board does not exist (for example, just deleted). 422 `validation_error`. |

- Each board has `id`, `title`, `created_at`, `owner` (`id` and `display_name`), `member_count` (the Owner counts too) and `card_count`.
- **Emails:** the answer never has the email of the Owner. The search looks in emails too, but only if the user also has `user.view`. Otherwise somebody could find out an email by searching for it.
- Opening, editing and deleting a board, and changing its members, work with the normal board endpoints: a system group counts on every board.

## Admin: the activity log (FR-ADM-08, FR-ADM-09, ADR 0012)

| Endpoint | What it does | Answers |
|---|---|---|
| `GET /api/v1/admin/activity` | The newest 50 changes, newest first. Filters, alone or together: `?board_id=...`, `?actor_id=...` (the user who **made** the change) and `?event=card.moved`. With `?before={activity_id}`: the next 50, older than that one (send the same filters). Needs `activity.read`. | 200 with `{"activities": [...], "names": {...}, "has_more": true}`. 403 `forbidden`. 404 `not_found` if the `before` row does not exist. 422 `validation_error`, also for an unknown event. |

- Each activity has `id`, `event`, `board_id` (null for admin events), `actor_id` (null if the account was deleted later), `payload` and `created_at`. The payload of each event is in `docs/requirements.md`.
- **`names`**: the log saves only IDs, so the answer has the name or title behind every ID on the page, as it is today: `{"<id>": "Ada"}`. It covers people, boards, lists, cards and groups, never emails. It also has the names of the board and the user in the filters, even when no row matches. An ID that is not there was deleted. Only a deleted board keeps its last title, from its `board.deleted` row.
- A filter that matches nothing, or an ID that does not exist, gives an empty list and not a 404. So the changes of a deleted board can still be found by its ID.
- **Why `before` and not page numbers:** new changes arrive all the time, and with page numbers they would push rows you already saw onto the next page.
- Reading the log is not saved in the log.

## Live events (FR-RT-04, FR-RT-05, ADR 0007)

After every saved change on a board, the service publishes one event to Redis, on the channel `board_events:{board_id}`. The WebSocket below sends them to the browsers.

```json
{
  "event": "card.moved",
  "board_id": "...",
  "actor_id": "...",
  "created_at": "2026-12-22T10:00:00Z",
  "payload": {"card_id": "...", "from_list_id": "...", "to_list_id": "...", "after_card_id": null, "version": 4}
}
```

- Every change is also saved in the `activity_log` table, in the same transaction (`app/services/activity.py`, ADR 0012). `GET /admin/activity` reads it.
- The event keys are the `ActivityEvent` enum (`app/core/events.py`), and the payload of each one is in `docs/requirements.md`. `actor_id` is the user who made the change.
- **After the commit, never before:** otherwise people could see a change that was then not saved. A refused change (403, 404, 409) publishes nothing.
- **If Redis cannot take the event, the request still succeeds,** because the change is already saved. The error is logged (`event not published`), and the others see the change when they load the board again.
- **Moves say "after which card", not a position number.** A move sometimes numbers the whole list again, so one number would not be enough, and the browser never sees positions.
- Deleting a list publishes only `list.deleted`: its cards go with it, without events of their own.

### The WebSocket: `/api/v1/boards/{board_id}/ws`

It only sends: changes are still made with the normal endpoints. Needs `board.view` on the board.

1. The browser connects and sends `{"token": "<access token>"}` within 10 seconds. The token is not in the URL, because URLs end up in server logs, and a browser cannot add an `Authorization` header to a WebSocket.
2. The API checks the token and the permission, starts listening to Redis, and sends `{"type": "ready"}`. **Load the board after "ready":** then no change can fall between loading and listening.
3. The API forwards every event of the board, in the shape above. Every 25 seconds it sends `{"type": "ping"}` (NFR-RT-03), so proxies keep the connection open and the browser can notice a dead one.

Messages about the connection have a `type`; events have an `event`. Anything the browser sends after the token is ignored.

| Close code | Reason | Meaning |
|---|---|---|
| 4401 | `unauthorized` | No token in time, or an invalid or expired one. |
| 4403 | `account_disabled` | The account was deactivated. |
| 4404 | `not_found` | The board does not exist, was deleted, or the user cannot see it (any more). |
| 1011 | | The API lost Redis. Connect again and reload the board. |
| 1012 | | The API is stopping or restarting. Connect again and reload the board. |

- Our own codes are 4000 + the HTTP status a normal endpoint would answer.
- The messages are in the generated frontend types (`BoardEvent`, `LiveControl`). OpenAPI does not describe WebSockets, so `scripts/export_openapi.py` adds them.
- **Losing access:** the account and the permission are checked again with every ping, so a deactivated account is disconnected within about 25 seconds. When `member.removed` is about the user of this connection, the check happens at once, so a removed member is disconnected immediately (FR-COL-09, FR-RT-07). A Super Admin who is removed stays connected, because they can still see every board. The token is only checked at the start: the connection stays open after its 15 minutes.
- Each open connection uses one connection to Redis, so the limit in `app/core/redis.py` is 2000 for each API process.

### What the web app does with it

The code is in `apps/web/src/features/realtime/`.

- **Connects once the board is on the screen,** and loads everything again after "ready". So opening a board loads it twice (the second time usually from Redis), but no change can be missed.
- **An event only says what to load again:** `card.*`, `list.*` and `board.updated` the whole board, `comment.*` the comments of that card (only if its window is open), anything else everything, also the comments and the pending invitations if they are open. So after `member.role_changed` the page gets the user's new `permissions` and shows or hides its buttons (FR-RT-07). The browser does not apply the payload itself: the API's answer is always right, whatever the order of the events. The price is one request per viewer for every change. Usually only the first one needs PostgreSQL, and the others get the copy from Redis (ADR 0016).
- **Reconnects** after 1, 2, 4... seconds, at most 30 (NFR-RT-03). If nothing arrives for 40 seconds, not even a ping, the connection counts as lost.
- **4401 and 4403:** renews the access token. If the API refuses that too, the session is over and the log-in page opens.
- **4404 or `board.deleted`:** goes to the dashboard with a message (FR-RT-08). If the user deleted or left the board on this page, only the message of that action shows (`leavePageKey`).

## Errors

Every error response has the same shape:

```json
{
  "error": {
    "code": "not_found",
    "message": "Board not found.",
    "details": null,
    "request_id": "3f2b9c1e-7a4d-4b8e-9c1f-2d5e6a7b8c9d"
  }
}
```

| Field | Meaning |
|---|---|
| `code` | A short, fixed name. The frontend checks this, never the message. |
| `message` | A sentence a person can read. It may change; do not compare it in code. |
| `details` | Extra information, or `null`. For `validation_error`: a list of `{"field", "message"}`. |
| `request_id` | The same value as the `X-Request-ID` response header. Use it to find the request in the logs. |

### Error codes

| Status | `code` | When |
|---|---|---|
| 400 | `invalid_token` | A link token (in a verification email or an invitation) is wrong, expired, revoked or already used. |
| 401 | `unauthorized` | Not logged in, or the token is invalid or expired. |
| 401 | `invalid_credentials` | Log-in with a wrong email or password. Both cases get the same answer, so log-in cannot reveal which emails have accounts. |
| 403 | `forbidden` | Logged in, but without the permission. |
| 403 | `email_not_verified` | The user must verify their email address first, e.g. to send an invitation. |
| 403 | `wrong_account` | The invitation was sent to another email address than this account's. |
| 403 | `account_disabled` | The account was deactivated (log-in, or any request with a token). |
| 404 | `not_found` | The thing does not exist, the URL does not exist, or the user may not know it exists (non-members of a board get 404, not 403). |
| 405 | `method_not_allowed` | The URL exists, but not with this method. The `Allow` header lists the methods. |
| 409 | `conflict` | The request clashes with the current state, e.g. a stale card version. |
| 409 | `already_verified` | The user asked to verify an account that is already verified. |
| 409 | `email_taken` | Sign-up with an email that already has an account, in any upper/lower case. |
| 422 | `validation_error` | The input is invalid. `details` lists each wrong field, or is `null` when only the database could not store a value (for example a text with the invisible "zero" character). Sent values are never echoed back. |
| 429 | `too_many_requests` | The user did something again too soon or too often, e.g. asked for a second verification email within a minute, or tried to log in 6 times. After a rate limit, the `Retry-After` header has the seconds to wait. |
| 500 | `internal_error` | A bug on the server. The message is general; the details are only in the logs. |
| 503 | `email_unavailable` | The mail server could not be reached or refused the email. |

New codes are added here when a feature needs one.

In the backend, services raise the classes from `app/core/errors.py`, e.g. `raise NotFoundError("Board not found.")`. They never build error responses themselves.

The health endpoints (`/health/live`, `/health/ready`) are the exception: they return a status report, not an error.

## Frontend client

- The frontend calls `/api/v1/...` on its own address. While developing, the Vite dev server forwards `/api` to the API (port 8000), so the browser sees one address and sends the refresh cookie.
- `apps/web/src/lib/api-client.ts` is the only place that calls the API. It adds the `Authorization: Bearer` header and turns every failure into an `ApiError` with `status`, `code`, `message`, `details` and `requestId` (from the error format above). If the server cannot be reached, the code is `network_error` and the status is 0. If the answer is not in our error format (for example a 502 from the proxy), the code is `unknown_error`.
- The access token is kept in memory only, in a small Zustand store (`apps/web/src/lib/session-store.ts`), never in localStorage or sessionStorage. The store also holds the status: `loading` (the app is asking the API if the refresh cookie is still good), `logged-in` or `logged-out`.
- **Restoring the session (FR-AUTH-04):** when the app starts it calls `POST /auth/refresh` (the browser sends the cookie). Success gives a new access token and the user stays logged in, also after a reload or a browser restart, until the refresh token expires (7 days). A refusal means logged out. If the server cannot be reached, the user is shown the log-in page.
- **Renewing while the app is open:** when a call answers 401 `unauthorized`, `apiFetch` gets a new token with the refresh cookie and repeats the call once. If the refresh is refused, the session ends and the user goes to the log-in page. A wrong password (401 `invalid_credentials`) never triggers a refresh. If another call already renewed the token, the call is only repeated.
- **One refresh at a time:** every refresh token works once, and using one a second time logs the user out everywhere (see above). So all calls that need a new token wait for the same refresh (`refreshSession` in `api-client.ts`).
- **Protected pages (FR-AUTH-06):** `RequireAuth` wraps every page that needs a user, and sends everyone else to `/login`. `PublicOnly` wraps log-in and sign-up and sends logged-in users to `/boards`, or back to an invitation (see "Accepting an invitation"). `/verify-email` and `/accept-invitation` are open to everyone. While the status is `loading` a "Loading..." screen is shown, so a logged-in user never sees a flash of the log-in page.
- **Log-out (FR-AUTH-05):** the "Log out" button in the header opens a dialog, "Are you sure you want to log out?". Only "Log out" in the dialog calls `POST /auth/logout`. After the answer, the token is dropped and everything TanStack Query holds is cleared, so the next person on this browser sees nothing of the previous user. If the call fails, the user stays logged in and sees the error, because the cookie is still valid.
- **Email verification (FR-AUTH-07 to FR-AUTH-09):** sign-up does not send an email. A user who is not verified sees a yellow banner under the header on every logged-in page, with a link to Settings. The Settings page (`/settings`, Account section) shows name, email and a "Verified" or "Not verified" badge. For an unverified user it has the "Verify account" button, which calls `POST /auth/send-verification-email`. The page shows the API's own message, as a toast, for `too_many_requests` (less than a minute since the last email), `email_unavailable` and `already_verified`. On `already_verified` it also asks for the user again, so the page updates.
- **The link in the email** opens `/verify-email?token=...`, which works for everyone, logged in or not. The page calls `POST /auth/verify-email` once and shows one of: verified, "This link does not work" (400 `invalid_token`, or no token in the link), or "We could not check the link" with a "Try again" button (the server could not be reached). The link works only once, so the page makes sure it sends the call once even when React runs effects twice in development (StrictMode). After success it asks for the user again, so the banner disappears at once.
- **Accepting an invitation (FR-COL-05, FR-AUTH-10):** the link in the invitation email opens `/accept-invitation?token=...` (`AcceptInvitationPage.tsx`). The page leads the person step by step:
  - **Not logged in:** "Log in" and "Create an account". Afterwards they come back to the invitation. `returnTo` (`src/features/auth/return-to.ts`) is kept in the browser's navigation state and not in the address, so nobody can make a log-in link that leads to another site, and the token is not copied into one more address. Only this page uses it: every other page still leads to the dashboard after a log-in.
  - **Not verified:** a button that sends the verification email. After verifying in another tab, the page updates when they come back to it. "I have verified it" checks again, for someone who opened the link on another device.
  - **Verified:** the page shows which account is used, and an "Accept invitation" button. Nothing is accepted without this click. Then the board opens, and the used link is not in the browser's history.
  - **Refused:** `invalid_token` shows "This invitation does not work", `wrong_account` offers to log out and use another account, `conflict` (already a member) links to the boards, and any other error can be tried again.
  - The page does not show the board name before accepting: the API does not give it, and the email already shows it.
- **Settings page (FR-AUTH-12, FR-SET-02 to FR-SET-04):** `/settings` has three cards: Account (email and verification, above), Profile and Preferences. Both forms have a **Save button**: nothing is sent while the user is choosing, and Save is off until something differs from the saved value. The result of a save (or an error from the server) is shown as a toast (`src/lib/notify.ts`), not inside the card. Form rules, such as an empty name, stay under the field.
  - **Profile:** the display name, with the same rules as the API (1 to 100 characters, spaces at both ends removed). Saving calls `PATCH /users/me`. The answer replaces the cached user, so the name and the initials in the header change at once.
  - **Preferences:** theme, time zone, date format and "Sort my boards by". Saving calls `PATCH /users/me/settings` with **only the keys that changed**. The answer (all the settings) goes into the cache (`['settings']`), and `ThemeSync` applies the theme from there, so the change applies at once, without logging in again (FR-SET-04). The time zone list comes from the browser (`Intl.supportedValuesOf`) plus `UTC`; the API checks the name again and refuses one it does not know.
  - Every setting has an effect on screen: the theme everywhere, the sort order on the dashboard, and the date format and time zone on the due dates of the board page (both below).
- **The name of the browser tab** says which page is open, the most exact part first: `Write the report | Roadmap | Boardly`. Every page sets it with `usePageTitle` (`apps/web/src/hooks/`), so a new page needs a line too. A board and an open card use the same data as the page, so a live rename changes the tab. While something loads, the name is only "Boardly".
- **Admin pages (FR-ADM-02 to FR-ADM-04, FR-ADM-07, FR-ADM-09):** `/admin/users`, `/admin/groups` and `/admin/activity` (`apps/web/src/features/admin/`), with a menu above them. `/admin` leads to the first page that the user may open.
  - **Who sees them:** the users page needs `user.view`, the groups page `group.view` and the activity log `activity.read`, from the `permissions` in `GET /users/me`, never by group name. The list is in `admin-pages.ts`: the header, the menu and `/admin` all use it. Without any of these permissions there is no "Admin" link in the header, and `RequirePermission` shows "You don't have access to this page" if they type the address. This is only for convenience: the API checks every request again.
  - **The list of users:** 20 users at a time, the newest accounts first, with "Show more". Each row has the name, email and system groups, and a badge only when something needs attention: "Not verified" or "Deactivated".
  - **Search:** by name or email. The page asks the API 300 ms after the user stops typing (`useDebouncedValue`), and keeps the old results until the new ones are here.
  - **Group filter:** a dropdown with the groups for the whole app, together with the search. The group is in the address (`/admin/users?group_id=...`), so "See users" on the groups page is a normal link to it. The dropdown needs `group.view`; without it, a group in the address is ignored, because the user could not see or remove that filter.
  - **The "..." menu of a user** (`UserMenu.tsx`) has only the actions the logged-in user has the permission for: "Edit name" (`user.update`), "Manage groups" (`group.assign` and `group.view`), and "Deactivate" or "Activate" and "Delete account" (`user.delete`, and never on your own row). If the API refuses, for example for the last Super Admin, the window stays open and says why.
  - **Groups:** a checkbox for each system group. Each click is saved at once, because the API changes one group at a time. The User group is locked, and so is a group with a permission that the logged-in user does not have. Taking a group away from yourself asks first.
  - **Deactivating** asks first, activating does not. **Deleting** asks for the email of the user, because it can delete boards too.
  - After each change the list is loaded again (`useAdminChange.ts`), and so is `GET /users/me` when it was your own account, so the header and the menus follow at once. A 404 means that another admin was faster: the list is loaded again too.
  - **The groups page (FR-ADM-03):** the groups for the whole app and the roles for one board, apart. A click on a group shows what it allows, with the descriptions from `GET /admin/permissions`, under titles made from the first part of the key (`permission-sections.ts`). "See users" on a group for the whole app shows who has it (needs `user.view`). The roles on a board do not have it: they are in the members window of each board.
  - **Custom groups** can be created, edited and deleted, each with its own permission key. Name and permissions are saved together with one Save button, because a change counts for everyone who has the group. Every error shows under the name, and the window scrolls up to it, because the list of permissions is long. For the same reason the buttons stay visible at the bottom. The permissions are sent only when they changed, so renaming a group never undoes a change of its permissions by another admin. A permission that the logged-in user does not have is locked, unless it is already in the group: then it can be taken out. "Select all" next to a section title ticks everything in that section that is not locked, and "Clear" unticks it. There is no button for all the sections at once, on purpose: it would make a second Super Admin group with one click.
  - **The activity log (FR-ADM-09):** one sentence for each change, for example "Ada moved the card "Report" from the list "To do" to the list "Done"", with the board and the time in the time zone of the reader. 50 at a time, with "Show more". The sentences and the names of the events are in `activity-events.ts`: a new event is a TypeScript error there until it has a sentence.
  - **Its filters:** a dropdown for the type of change, and a click on a user (what they **did**) or on a board in any row. They are in the address (`?board_id=...&actor_id=...&event=card.moved`), so they stay after a reload and another page can link to them.
  - **How it stays fresh:** it asks the API again every 30 seconds, and at once with "Refresh", which also shows a toast. It does not use the live events: those are for one board, and admin events are never sent live. After "Show more" the automatic updates are paused until "Refresh", because new rows would move the ones being read, and every update would load all the pages again. They also stop while the browser tab is hidden. If an automatic update fails, the rows stay without a message.
- **Dashboard (FR-BRD-01, FR-BRD-02):** `/boards` (`apps/web/src/features/boards/`) shows the boards from `GET /boards`, each with the user's role as a badge. It has loading, error (with "Try again") and empty states.
  - **Order:** the page sorts the boards itself, by the "Sort my boards by" setting: last activity, name or date created. It waits for the settings before showing the boards, so they do not change places. If the settings cannot be loaded, it uses last activity.
  - **"Last activity"** is the board's `updated_at` for now. It changes when the title or description is edited, not when a list or card changes.
  - **Create board:** a dialog with a title and an optional description, with the same limits as the API. After a success the dialog closes, a toast shows, and the list is loaded again. An error stays in the dialog, and the typed text is kept.
  - Each board is a link to its board page.
- **Board page (FR-BRD-05, FR-CRD-01 to FR-CRD-08, FR-COL-01 to FR-COL-10):** `/boards/{board_id}` (`apps/web/src/features/board-view/`) shows one board: its title, description, members, lists and cards. The board can be edited and deleted, and its lists added, renamed, dragged and deleted. Cards can be added, dragged, opened, edited, assigned to members and deleted.
  - **Loading:** one call, `GET /boards/{board_id}/view`, has the board, its lists, cards and members (NFR-PERF-04). The page keeps the answer in one place (`useBoardView`) and loads all of it again after any change. The cards of all the lists come together, and the page groups them by `list_id`, keeping the order of the API.
  - **Errors:** a 404 (no such board, or not a member) and a 422 (the address does not hold a valid ID) both show "Board not found". Any other error shows a message with "Try again".
  - **Due dates** (`src/lib/dates.ts`): shown in the user's date format. A card is overdue when today, in the user's time zone, is after its due date. If the settings cannot be loaded, the page uses the API's defaults (DD/MM/YYYY, UTC).
  - **Buttons:** the page shows only the actions in the board's `permissions`, by permission key, never by role name. This is only for convenience: the API checks every request again.
  - **Board (FR-BRD-03, FR-BRD-04):** the "..." menu in the header has "Edit board" and "Delete board", each with a dialog. Editing uses the same form as "Create board" (`BoardForm`); an empty description removes it. After a delete the user goes to the dashboard, and everything the page held about the board is dropped, so the browser's Back button shows "Board not found" and not the old board.
  - **Members (FR-COL-08 to FR-COL-10):** the circles in the header open the members window (`apps/web/src/features/members/`). It lists everyone with their role, the Owner first.
    - **Who sees which buttons** (`member-rules.ts`): with `member.manage`, a role dropdown and "Remove" next to Editors and Viewers. With `member.manage_admins` also next to Admins, and next to the Owner: only the Owner and a Super Admin have this permission, so if somebody else is the Owner, the user is a Super Admin. Nobody has buttons next to their own name. "Leave board" shows for every member except the Owner.
    - **Changing a role** saves at once. If the API refuses, the old role is back and the window says why.
    - **Questions first:** removing someone, leaving, and giving the Owner another role. When the Owner is changed or removed, the question says that the board gets a new Owner, or that the board is deleted if nobody else is on it.
    - After leaving, the user goes to the dashboard. The window has no address of its own.
  - **Invitations (FR-COL-01, FR-COL-02, FR-COL-07):** with `member.manage`, the board header has a "Share" button. Its window has a form to invite someone by email, and the pending invitations. The members window shows only the members.
    - The window opens with the cursor in the email field.
    - **Roles:** the form starts with Viewer, the role with the fewest permissions. Only with `member.manage_admins` can the user offer Admin, or revoke an invitation that offers it. The others see it without buttons.
    - **An unverified user** gets a link to Settings instead of the form. They can still see and revoke invitations.
    - **"Revoke"** does not ask first, because a new invitation can be sent. If somebody else was faster, the window says so and loads the list again.
    - **"Send again"** on an expired invitation sends a normal new one with the same email and role. The API closes the expired one.
    - **Loading:** the list is loaded when the window opens, because most visits do not need it. `member.added` loads it again, so a person who accepts leaves the list live. Sending and revoking publish no event, so another Admin sees them the next time the list is loaded.
    - The expiry day is shown in the user's time zone and date format.
  - **Lists (FR-LST-01 to FR-LST-03):** "Add list" opens a small form after the last list. It stays open after saving, so several lists can be added in a row; Escape or "Close" closes it. The "..." menu of a list has "Rename" and "Delete", each with a dialog. The delete dialog says how many cards will be deleted too. After each change the page loads the board again. An error from the API stays in the form or the dialog.
  - **Adding cards (FR-CRD-01):** "Add card" at the bottom of each list opens the same small form as "Add list" (`AddForm`). After each card the page loads the board again and scrolls to the new one.
  - **Dragging cards (FR-RT-01 to FR-RT-03, FR-RT-06):** with `card.update`, a card can be dragged within its list or to another one, with dnd-kit. With a mouse, a drag starts after 5 pixels, so a click still opens the card. On a touch screen, it starts after holding the card for a moment, so a swipe still scrolls. Escape cancels a drag. Without `card.update`, nothing can be dragged. Dragging with the keyboard (FR-RT-11) is not built yet; "Move" in the card window works with the keyboard.
    - **The screen first (FR-RT-02, NFR-PERF-01):** `useMoveCard` keeps a list of the moves that are not saved yet and shows them on top of the saved cards, so the card moves at once. Then it calls `POST .../cards/{card_id}/move` with the card it was dropped after. If the API refuses, the move is dropped from the list: the card is back in its old place, a toast says why, and the page loads the board again.
    - **Quick moves:** moves are sent one at a time, and each reads the card's `version` just before it is sent. So a second move of the same card sends the version that the first one got, and is not refused by mistake.
    - A card dropped where it already was sends nothing.
  - **Dragging lists (FR-LST-04):** with `list.update`, a list is dragged by its title to change the order. It works like dragging a card: `useMoveList` shows the move at once, calls `POST .../lists/{list_id}/move` with the list it was dropped after, and puts the list back with a toast if the API refuses. There is no version to send: if two people move the same list, the last move wins. The "..." menu is not part of the drag area, because its dialogs would pass their mouse events to it.
  - **Card window (FR-CRD-03):** clicking a card opens a window over the board with all its details, at `/boards/{board_id}/cards/{card_id}`. The address alone decides if the window is open, so a card can be shared as a link and stays open after a reload. The window uses the cards the board page already loaded, so only the comments are loaded when it opens. A card that is not on the board shows "Card not found", with the board still usable behind it. Closing it goes back to the board and leaves no extra step in the browser's history. Known gap: someone who is not logged in and opens a shared link lands on the dashboard after logging in, not on the card.
  - **Editing a card (FR-CRD-04, FR-CRD-05):** with `card.update`, the card window has "Edit" for the title and description, and "Set due date" or "Change due date". Only what changed is sent. An empty description removes it, and "Remove" clears the due date. The date field is the browser's own, so while editing it shows the date in the browser's format, not the one from Settings. Only one part can be edited at a time, because each save changes the card's version. While editing, Escape cancels the edit and a click outside does nothing.
  - **Moving without dragging (FR-RT-10):** with `card.update`, "Move" in the card window opens a small form to pick a list and a position. It makes the same kind of move as a drop: the form turns the position into "after this card", so no position number is sent. `useMoveCard` is called in `BoardPage`, the parent of the lists and the window, so a move made in the window shows on the board at once. While it is being saved, the edit buttons are hidden: the move gives the card a new version, so an edit that started before it was saved would be refused with a 409.
  - **Two people saving the same card (FR-CRD-08):** `useCardEdit` sends the version the card had when the user **started** editing, even if the page has loaded a newer one since. On a 409 nothing is saved: the page loads the board again, and the form shows the new version next to the text the user typed. Saving again then sends the new version, so replacing it is the user's choice. Fields the user did not touch are never sent, so they cannot replace the other person's change.
  - **Assigning people (FR-CRD-06):** with `card.update`, "Assign people" in the card window opens a menu of the board's members, with a check mark next to the assigned ones. Each click is saved at once and the menu stays open. It never causes a 409, because assigning does not change the card's version.
  - **Comments (FR-CMT-01 to FR-CMT-04):** under the description in the card window (`src/features/comments/`). On a phone they come last, after the due date and the people.
    - **Buttons:** the box to write needs `comment.create`. "Edit" shows on the user's own comments only. "Delete" shows on their own comments, and on everyone's with `comment.delete_any`; it asks first. The API checks all of this again.
    - **Pages:** "Show older comments" loads the next 20. If the API answers 404, because the comment we asked "before" was just deleted, "Load the comments again" starts from the newest.
    - **Text that is not sent yet** is not lost by accident: Escape and a click outside do not close the window. The form marks itself with an attribute, and the window looks for it (`unsaved-comment.ts`). While editing a comment, Escape cancels the edit. The "X" still closes the window.
    - The time is in the user's time zone and date format. The comment of a deleted account shows "Deleted user".
  - **Success messages:** every change made on the board (moving, adding, editing, assigning, commenting, deleting) shows a toast once the API has saved it, for example "Card moved.". A move shows on screen first, so its toast tells the user it is really saved.
  - **Deleting a card (FR-CRD-07):** with `card.delete`, the "..." menu of the card window has "Delete card", with a confirmation. After a delete the window closes and the page loads the board again.
- TypeScript types come from the API's OpenAPI schema (NFR-MNT-03). After changing an endpoint or a schema, run `npm run generate:api` in `apps/web` and commit `src/lib/api-types.ts`. The command does not need a running API: `apps/api/scripts/export_openapi.py` prints the schema (the same one `GET /openapi.json` serves) and `openapi-typescript` turns it into the types file.
- **CI check:** the job "api types are up to date" in `web-ci.yml` runs the same command and fails if the result differs from the committed file. Its message tells the developer to run `npm run generate:api`. Known gap: the schema does not describe our error body (`{"error": {...}}`), so a change to that shape is not caught.
- `src/lib/api-client.test.ts` tests `apiFetch` with a fake `fetch`: the token header, JSON body, 204, our error shape, a non-standard error body, a network failure and a cancelled request.
- The sign-up and log-in pages (`apps/web/src/features/auth/`) call `POST /auth/sign-up` and `POST /auth/login`. Sign-up does not log the user in, so the page logs in right after with the same details. The access token goes into memory and the page opens `/boards`. The forms check the same limits as the API (email format, password 8 to 128 characters, display name up to 100) before sending, and the API checks again.
- Page tests use MSW (`src/test/server.ts`) as a fake API: each test says what the "API" answers, and a request nobody planned for fails the test.

## Request ID

- Every response has an `X-Request-ID` header.
- A client may send its own `X-Request-ID` (letters, digits, `-`, `_`, `.`, at most 64 characters). It is kept; anything else is replaced by a new UUID.

## Logs

- One JSON object per line, written to stdout (NFR-OBS-01).
- One `request` line per request: `time`, `level`, `request_id`, `method`, `path`, `status`, `duration_ms`, `user_id`.
- Unexpected errors add an `unhandled error` line with the traceback.
- Never logged (NFR-OBS-02): passwords, tokens, request bodies and query strings. Only the path is logged, because a query string can hold a token.
