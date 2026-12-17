# API conventions

Rules every endpoint follows. The code lives in `apps/api/app/core/`.

## URLs

- Every feature endpoint starts with `/api/v1`. The health checks (`/health/live`, `/health/ready`) do not: they are for Docker and load balancers.
- Resources are plural nouns, e.g. `/api/v1/boards/{board_id}`.
- **Exception:** auth endpoints are actions, grouped under `/api/v1/auth/`: `sign-up`, and later `login`, `refresh` and `logout`.
- Public endpoints (no log-in needed): the health checks and `POST /api/v1/auth/sign-up`. Every other endpoint will need a logged-in user.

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
| 403 | `forbidden` | Logged in, but without the permission. |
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
