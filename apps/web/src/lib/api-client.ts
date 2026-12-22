// The one place that talks to the Boardly API. Every feature calls apiFetch().
//
// - Adds the access token to every request.
// - Turns every failure into an ApiError, so a page handles one kind of error.
//   The API's own error body is described in docs/api.md.
// - When the access token has expired (401), gets a new one with the refresh cookie and
//   repeats the request once (FR-AUTH-04).

import type { components } from '@/lib/api-types'
import { endSession, getAccessToken, startSession } from '@/lib/session-store'

// Every feature endpoint starts with this (Vite forwards it to the API while developing).
export const API_PREFIX = '/api/v1'

const HTTP_NO_CONTENT = 204
const HTTP_UNAUTHORIZED = 401
const HTTP_FORBIDDEN = 403

const NETWORK_ERROR_MESSAGE =
  'Cannot reach the server. Check your connection and try again.'
const UNKNOWN_ERROR_MESSAGE = 'Something went wrong. Please try again.'

export class ApiError extends Error {
  // The HTTP status (401, 404, ...). 0 means the request never reached the server.
  readonly status: number
  // A short code the code can check, e.g. "invalid_credentials". See docs/api.md.
  readonly code: string
  // Extra information, e.g. the list of invalid fields for a 422.
  readonly details: unknown
  // The ID of the request: give it to the backend developer to find it in the logs.
  readonly requestId: string | null

  constructor(init: {
    status: number
    code: string
    message: string
    details?: unknown
    requestId?: string | null
  }) {
    super(init.message)
    this.name = 'ApiError'
    this.status = init.status
    this.code = init.code
    this.details = init.details ?? null
    this.requestId = init.requestId ?? null
  }
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  // Sent as JSON.
  body?: unknown
  // Lets TanStack Query cancel the request when the page no longer needs it.
  signal?: AbortSignal
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

// Builds an ApiError from the response. The API answers errors as
// {"error": {"code", "message", "details", "request_id"}}.
// Anything else (for example a 502 from the proxy when the API is down) gets a general message.
function errorFromResponse(status: number, data: unknown): ApiError {
  const error = isRecord(data) ? data.error : undefined
  if (
    isRecord(error) &&
    typeof error.code === 'string' &&
    typeof error.message === 'string'
  ) {
    return new ApiError({
      status,
      code: error.code,
      message: error.message,
      details: error.details,
      requestId: typeof error.request_id === 'string' ? error.request_id : null,
    })
  }
  return new ApiError({
    status,
    code: 'unknown_error',
    message: UNKNOWN_ERROR_MESSAGE,
  })
}

// One try: sends the request and returns the answer, or throws an ApiError.
async function request<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const headers = new Headers()
  const token = getAccessToken()
  if (token !== null) headers.set('Authorization', `Bearer ${token}`)
  if (options.body !== undefined)
    headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(API_PREFIX + path, {
      method: options.method ?? 'GET',
      headers,
      body:
        options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    })
  } catch (error) {
    // A cancelled request is not a failure: pass it on as it is.
    if (options.signal?.aborted) throw error
    throw new ApiError({
      status: 0,
      code: 'network_error',
      message: NETWORK_ERROR_MESSAGE,
    })
  }

  // 204 means "done, nothing to send back" (log-out, verify email, ...).
  if (response.status === HTTP_NO_CONTENT) return undefined as T

  // If the body is not JSON, data stays null.
  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) throw errorFromResponse(response.status, data)
  return data as T
}

// The refresh token is in the cookie, so the browser sends it by itself.
// Returns true if we got a new access token, and false if the API refused (the session is over).
// Any other failure (server down, no network) is thrown: the session may still be good.
async function requestNewToken(): Promise<boolean> {
  try {
    const token = await request<components['schemas']['TokenRead']>(
      '/auth/refresh',
      { method: 'POST' },
    )
    startSession(token.access_token)
    return true
  } catch (error) {
    const isRefused =
      error instanceof ApiError &&
      (error.status === HTTP_UNAUTHORIZED || error.status === HTTP_FORBIDDEN)
    if (!isRefused) throw error
    endSession()
    return false
  }
}

// Each refresh token works only once, and using one a second time makes the API log the
// user out everywhere. So only one refresh runs at a time: everyone who needs it waits for
// the same one.
let refreshInProgress: Promise<boolean> | null = null

export function refreshSession(): Promise<boolean> {
  refreshInProgress ??= requestNewToken().finally(() => {
    refreshInProgress = null
  })
  return refreshInProgress
}

// Call it when the API refused `tokenUsed`. Returns false if the session is over.
export async function renewToken(tokenUsed: string | null): Promise<boolean> {
  // Someone else may have renewed the token in the meantime. Then there is nothing to do.
  if (getAccessToken() !== tokenUsed) return true
  return refreshSession()
}

// Only a 401 "unauthorized" means the access token is missing, wrong or expired, so only that
// is worth a refresh. A wrong password at log-in is a different code (invalid_credentials).
function isExpiredToken(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    error.status === HTTP_UNAUTHORIZED &&
    error.code === 'unauthorized'
  )
}

export async function apiFetch<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const tokenUsed = getAccessToken()
  try {
    return await request<T>(path, options)
  } catch (error) {
    // Not logged in at all: there is nothing to renew.
    if (tokenUsed === null || !isExpiredToken(error)) throw error

    if (!(await renewToken(tokenUsed))) throw error
    return request<T>(path, options)
  }
}
