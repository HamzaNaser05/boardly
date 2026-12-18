# API conventions

Rules every endpoint follows. The code lives in `apps/api/app/core/`.

## URLs

- Every feature endpoint starts with `/api/v1`. The health checks (`/health/live`, `/health/ready`) do not: they are for Docker and load balancers.
- Resources are plural nouns, e.g. `/api/v1/boards/{board_id}`.
- **Exception:** auth endpoints are actions, grouped under `/api/v1/auth/`: `sign-up`, `login`, `refresh` and `logout`.
- Public endpoints (no access token needed): the health checks and the four auth endpoints (`refresh` and `logout` use the refresh token cookie instead). Every other endpoint needs a logged-in user.

## Authentication

Two tokens (NFR-SEC-02, NFR-SEC-03):

| Token | Lifetime | Where it lives | Used for |
|---|---|---|---|
| Access token (JWT) | 15 minutes | The frontend's memory | Every request: `Authorization: Bearer <access_token>` |
| Refresh token (random text) | 7 days | Cookie `refresh_token` | Only `POST /api/v1/auth/refresh` and `/logout` |

The cookie is `HttpOnly` (page scripts cannot read it), `Secure` (HTTPS only; browsers also allow `http://localhost`), `SameSite=Lax` and `Path=/api/v1/auth` (sent only to the auth endpoints). The database stores only the SHA-256 hash of each refresh token, in `refresh_tokens`.

| Endpoint | What it does | Answers |
|---|---|---|
| `POST /api/v1/auth/login` | Checks email and password. | 200 with the access token, and sets the cookie. 401 `invalid_credentials`, 403 `account_disabled`. |
| `POST /api/v1/auth/refresh` | Swaps the cookie's refresh token for a new access token and a new refresh token (rotation: each refresh token works once). | 200 with the access token, and a new cookie. 401 `unauthorized` if the cookie is missing, unknown, expired or already used. 403 `account_disabled`. |
| `POST /api/v1/auth/logout` | Revokes the cookie's refresh token and deletes the cookie. | Always 204, also with no cookie or an already revoked one, so it is safe to call twice. |

- **Reuse alarm:** if a refresh token that was already used comes back, someone may have stolen it. All of that user's refresh tokens are revoked (every device must log in again), a warning is logged with the user ID (never the token), and the answer is 401.
- Two refreshes with the same token at the same moment: the second waits for the first (the row is locked with `SELECT ... FOR UPDATE`), then sees the token already used and sets off the reuse alarm. The frontend must therefore send only one refresh at a time.
- Missing, invalid or expired access token: 401 `unauthorized`, with the header `WWW-Authenticate: Bearer`.
- The user is loaded on every request, so a deleted account gets 401 and a deactivated one gets 403 `account_disabled` at once, even with an unexpired token.
- In the backend, protect an endpoint by adding a `user: CurrentUserDep` parameter (`app/core/dependencies.py`).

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
| 401 | `unauthorized` | Not logged in, or the token is invalid or expired. |
| 401 | `invalid_credentials` | Log-in with a wrong email or password. Both cases get the same answer, so log-in cannot reveal which emails have accounts. |
| 403 | `forbidden` | Logged in, but without the permission. |
| 403 | `account_disabled` | The account was deactivated (log-in, or any request with a token). |
| 404 | `not_found` | The thing does not exist, the URL does not exist, or the user may not know it exists (non-members of a board get 404, not 403). |
| 405 | `method_not_allowed` | The URL exists, but not with this method. The `Allow` header lists the methods. |
| 409 | `conflict` | The request clashes with the current state, e.g. a stale card version. |
| 409 | `email_taken` | Sign-up with an email that already has an account, in any upper/lower case. |
| 422 | `validation_error` | The input is invalid. `details` lists each wrong field. Sent values are never echoed back. |
| 500 | `internal_error` | A bug on the server. The message is general; the details are only in the logs. |

New codes are added here when a feature needs one.

In the backend, services raise the classes from `app/core/errors.py`, e.g. `raise NotFoundError("Board not found.")`. They never build error responses themselves.

The health endpoints (`/health/live`, `/health/ready`) are the exception: they return a status report, not an error.

## Request ID

- Every response has an `X-Request-ID` header.
- A client may send its own `X-Request-ID` (letters, digits, `-`, `_`, `.`, at most 64 characters). It is kept; anything else is replaced by a new UUID.

## Logs

- One JSON object per line, written to stdout (NFR-OBS-01).
- One `request` line per request: `time`, `level`, `request_id`, `method`, `path`, `status`, `duration_ms`, `user_id`.
- Unexpected errors add an `unhandled error` line with the traceback.
- Never logged (NFR-OBS-02): passwords, tokens, request bodies and query strings. Only the path is logged, because a query string can hold a token.
