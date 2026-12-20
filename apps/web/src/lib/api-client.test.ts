import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError, apiFetch } from '@/lib/api-client'
import {
  endSession,
  getAccessToken,
  startSession,
  useSessionStore,
} from '@/lib/session-store'

// A fake fetch: no real server is called. Each test says what the "server" answers.
const fetchMock = vi.fn<typeof fetch>()

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

// fetch accepts a string, a URL or a Request. apiFetch always sends a string.
function urlOf(input: Parameters<typeof fetch>[0]): string {
  if (typeof input === 'string') return input
  return input instanceof URL ? input.href : input.url
}

// Runs apiFetch and returns the error it throws (fails the test if it does not throw).
async function catchError(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise
  } catch (error) {
    return error
  }
  throw new Error('Expected apiFetch to throw, but it did not.')
}

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  endSession()
})

afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

describe('apiFetch: requests', () => {
  it('calls /api/v1 + the path with GET by default', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ ok: true }))

    await apiFetch('/users/me')

    const [url, init] = fetchMock.mock.calls[0] ?? []
    expect(url).toBe('/api/v1/users/me')
    expect(init?.method).toBe('GET')
  })

  it('sends the access token as a Bearer header', async () => {
    startSession('abc123')
    fetchMock.mockResolvedValue(jsonResponse({}))

    await apiFetch('/users/me')

    const headers = new Headers(fetchMock.mock.calls[0]?.[1]?.headers)
    expect(headers.get('Authorization')).toBe('Bearer abc123')
  })

  it('sends no Authorization header when there is no token', async () => {
    fetchMock.mockResolvedValue(jsonResponse({}))

    await apiFetch('/users/me')

    const headers = new Headers(fetchMock.mock.calls[0]?.[1]?.headers)
    expect(headers.has('Authorization')).toBe(false)
  })

  it('sends the body as JSON', async () => {
    fetchMock.mockResolvedValue(jsonResponse({}))

    await apiFetch('/auth/login', {
      method: 'POST',
      body: { email: 'a@b.com' },
    })

    const init = fetchMock.mock.calls[0]?.[1]
    expect(init?.method).toBe('POST')
    expect(init?.body).toBe('{"email":"a@b.com"}')
    expect(new Headers(init?.headers).get('Content-Type')).toBe(
      'application/json',
    )
  })
})

describe('apiFetch: successful answers', () => {
  it('returns the JSON body', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ display_name: 'Hamza Naser' }))

    const data = await apiFetch<{ display_name: string }>('/users/me')

    expect(data).toEqual({ display_name: 'Hamza Naser' })
  })

  it('returns undefined for 204 (nothing to send back)', async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }))

    const data = await apiFetch('/auth/logout', { method: 'POST' })

    expect(data).toBeUndefined()
  })
})

describe('apiFetch: errors', () => {
  it("turns the API's error body into an ApiError", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: 'invalid_credentials',
            message: 'Wrong email or password.',
            details: null,
            request_id: 'req-1',
          },
        },
        401,
      ),
    )

    const error = await catchError(apiFetch('/auth/login'))

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 401,
      code: 'invalid_credentials',
      message: 'Wrong email or password.',
      details: null,
      requestId: 'req-1',
    })
  })

  it('keeps the details of a validation error (422)', async () => {
    const details = [{ field: 'email', message: 'Not a valid email.' }]
    fetchMock.mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: 'validation_error',
            message: 'The request is not valid.',
            details,
            request_id: 'req-2',
          },
        },
        422,
      ),
    )

    const error = await catchError(apiFetch('/auth/signup'))

    expect(error).toMatchObject({ status: 422, details })
  })

  it('uses a general error when the body is not in our shape', async () => {
    fetchMock.mockResolvedValue(new Response('Bad Gateway', { status: 502 }))

    const error = await catchError(apiFetch('/users/me'))

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 502,
      code: 'unknown_error',
      message: 'Something went wrong. Please try again.',
      requestId: null,
    })
  })

  it('uses a general error when the JSON has no "error" object', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ detail: 'Not found' }, 404))

    const error = await catchError(apiFetch('/nope'))

    expect(error).toMatchObject({ status: 404, code: 'unknown_error' })
  })

  it('turns a network failure into network_error with status 0', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))

    const error = await catchError(apiFetch('/users/me'))

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 0, code: 'network_error' })
  })

  it('passes a cancelled request on unchanged (it is not an ApiError)', async () => {
    const controller = new AbortController()
    const abortError = new DOMException('Aborted', 'AbortError')
    fetchMock.mockImplementation(() => {
      controller.abort()
      return Promise.reject(abortError)
    })

    const error = await catchError(
      apiFetch('/users/me', { signal: controller.signal }),
    )

    expect(error).toBe(abortError)
    expect(error).not.toBeInstanceOf(ApiError)
  })
})

describe('apiFetch: renewing an expired access token', () => {
  const ME = '/api/v1/users/me'
  const REFRESH = '/api/v1/auth/refresh'

  function errorResponse(code: string, status: number): Response {
    return jsonResponse(
      { error: { code, message: 'Message.', details: null, request_id: 'r' } },
      status,
    )
  }

  function newToken(token: string): Response {
    return jsonResponse({
      access_token: token,
      token_type: 'bearer',
      expires_in: 900,
    })
  }

  // Which URLs were called, in order.
  function calledUrls(): string[] {
    return fetchMock.mock.calls.map(([url]) => urlOf(url))
  }

  function bearerOf(callIndex: number): string | null {
    const headers = new Headers(fetchMock.mock.calls[callIndex]?.[1]?.headers)
    return headers.get('Authorization')
  }

  it('gets a new token and repeats the request once', async () => {
    startSession('old')
    let meCalls = 0
    fetchMock.mockImplementation((url) => {
      if (urlOf(url) === REFRESH) return Promise.resolve(newToken('new'))
      meCalls += 1
      return Promise.resolve(
        meCalls === 1
          ? errorResponse('unauthorized', 401)
          : jsonResponse({ name: 'Hamza' }),
      )
    })

    const data = await apiFetch('/users/me')

    expect(data).toEqual({ name: 'Hamza' })
    expect(calledUrls()).toEqual([ME, REFRESH, ME])
    expect(bearerOf(0)).toBe('Bearer old')
    expect(bearerOf(2)).toBe('Bearer new')
    expect(getAccessToken()).toBe('new')
  })

  it('sends only one refresh when many requests expire together', async () => {
    startSession('old')
    fetchMock.mockImplementation((url, init) => {
      if (urlOf(url) === REFRESH) return Promise.resolve(newToken('new'))
      const bearer = new Headers(init?.headers).get('Authorization')
      return Promise.resolve(
        bearer === 'Bearer old'
          ? errorResponse('unauthorized', 401)
          : jsonResponse({ ok: true }),
      )
    })

    const results = await Promise.all([
      apiFetch('/users/me'),
      apiFetch('/users/me/settings'),
      apiFetch('/users/me'),
    ])

    expect(results).toEqual([{ ok: true }, { ok: true }, { ok: true }])
    expect(calledUrls().filter((url) => url === REFRESH)).toHaveLength(1)
  })

  it('only repeats the request when another one already renewed the token', async () => {
    startSession('old')
    let meCalls = 0
    fetchMock.mockImplementation(() => {
      meCalls += 1
      if (meCalls === 1) {
        // While this request was on its way, another one got a new token.
        startSession('newer')
        return Promise.resolve(errorResponse('unauthorized', 401))
      }
      return Promise.resolve(jsonResponse({ ok: true }))
    })

    await apiFetch('/users/me')

    expect(calledUrls()).toEqual([ME, ME])
    expect(bearerOf(1)).toBe('Bearer newer')
  })

  it('ends the session and throws the first error when the refresh is refused', async () => {
    startSession('old')
    // Both the request and the refresh are refused.
    fetchMock.mockImplementation(() =>
      Promise.resolve(errorResponse('unauthorized', 401)),
    )

    const error = await catchError(apiFetch('/users/me'))

    expect(error).toMatchObject({ status: 401, code: 'unauthorized' })
    expect(calledUrls()).toEqual([ME, REFRESH])
    expect(useSessionStore.getState().status).toBe('logged-out')
    expect(getAccessToken()).toBeNull()
  })

  it('keeps the session when the server cannot be reached during the refresh', async () => {
    startSession('old')
    fetchMock.mockImplementation((url) =>
      urlOf(url) === REFRESH
        ? Promise.reject(new TypeError('Failed to fetch'))
        : Promise.resolve(errorResponse('unauthorized', 401)),
    )

    const error = await catchError(apiFetch('/users/me'))

    expect(error).toMatchObject({ status: 0, code: 'network_error' })
    // We do not know that the session is over, so the user is not thrown out.
    expect(useSessionStore.getState().status).toBe('logged-in')
    expect(getAccessToken()).toBe('old')
  })

  it('does not loop when the repeated request is refused again', async () => {
    startSession('old')
    fetchMock.mockImplementation((url) =>
      Promise.resolve(
        urlOf(url) === REFRESH
          ? newToken('new')
          : errorResponse('unauthorized', 401),
      ),
    )

    const error = await catchError(apiFetch('/users/me'))

    expect(error).toMatchObject({ status: 401, code: 'unauthorized' })
    expect(calledUrls()).toEqual([ME, REFRESH, ME])
  })

  it('also renews for the auth calls that need a logged-in user', async () => {
    startSession('old')
    let calls = 0
    fetchMock.mockImplementation((url) => {
      if (urlOf(url) === REFRESH) return Promise.resolve(newToken('new'))
      calls += 1
      return Promise.resolve(
        calls === 1
          ? errorResponse('unauthorized', 401)
          : new Response(null, { status: 204 }),
      )
    })

    await apiFetch('/auth/send-verification-email', { method: 'POST' })

    expect(calledUrls()).toEqual([
      '/api/v1/auth/send-verification-email',
      REFRESH,
      '/api/v1/auth/send-verification-email',
    ])
  })

  it('does not refresh for a wrong password', async () => {
    startSession('old')
    fetchMock.mockResolvedValue(errorResponse('invalid_credentials', 401))

    const error = await catchError(
      apiFetch('/auth/login', { method: 'POST', body: {} }),
    )

    expect(error).toMatchObject({ code: 'invalid_credentials' })
    expect(calledUrls()).toEqual(['/api/v1/auth/login'])
  })

  it('does not refresh when nobody is logged in', async () => {
    fetchMock.mockResolvedValue(errorResponse('unauthorized', 401))

    await catchError(apiFetch('/users/me'))

    expect(calledUrls()).toEqual([ME])
  })
})
