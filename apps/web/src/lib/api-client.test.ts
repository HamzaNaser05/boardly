import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '@/lib/access-token'
import { ApiError, apiFetch } from '@/lib/api-client'

// A fake fetch: no real server is called. Each test says what the "server" answers.
const fetchMock = vi.fn<typeof fetch>()

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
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
  setAccessToken(null)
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
    setAccessToken('abc123')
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
