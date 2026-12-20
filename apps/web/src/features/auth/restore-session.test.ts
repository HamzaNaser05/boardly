import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { getAccessToken, useSessionStore } from '@/lib/session-store'
import { resetSession } from '@/test/session'

import { restoreSession } from './restore-session'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  resetSession()
})

afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

describe('restoreSession', () => {
  it('logs the user in when the refresh cookie is still good', async () => {
    fetchMock.mockImplementation(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            access_token: 'fresh',
            token_type: 'bearer',
            expires_in: 900,
          }),
          { status: 200 },
        ),
      ),
    )

    await restoreSession()

    expect(useSessionStore.getState().status).toBe('logged-in')
    expect(getAccessToken()).toBe('fresh')
    const [url, init] = fetchMock.mock.calls[0] ?? []
    expect(url).toBe('/api/v1/auth/refresh')
    expect(init?.method).toBe('POST')
  })

  it('logs the user out when there is no good cookie', async () => {
    fetchMock.mockImplementation(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            error: {
              code: 'unauthorized',
              message: 'Log in again.',
              details: null,
              request_id: 'r',
            },
          }),
          { status: 401 },
        ),
      ),
    )

    await restoreSession()

    expect(useSessionStore.getState().status).toBe('logged-out')
    expect(getAccessToken()).toBeNull()
  })

  it('shows the log-in page when the server cannot be reached', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))

    await restoreSession()

    expect(useSessionStore.getState().status).toBe('logged-out')
  })

  it('sends only one refresh when it is called twice at the same time', async () => {
    fetchMock.mockImplementation(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            access_token: 'fresh',
            token_type: 'bearer',
            expires_in: 900,
          }),
          { status: 200 },
        ),
      ),
    )

    // React runs effects twice in development (StrictMode).
    await Promise.all([restoreSession(), restoreSession()])

    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
