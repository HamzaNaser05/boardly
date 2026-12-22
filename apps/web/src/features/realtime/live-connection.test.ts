// @vitest-environment jsdom
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { startSession, useSessionStore } from '@/lib/session-store'
import { FakeWebSocket } from '@/test/fake-websocket'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import { connectToBoard } from './live-connection'

startFakeApi()

const CONNECTION_LOST = 1006

function connect() {
  const handlers = {
    onReady: vi.fn(),
    onEvent: vi.fn(),
    onLost: vi.fn(),
    onGone: vi.fn(),
  }
  return { ...handlers, stop: connectToBoard('b1', handlers) }
}

const openedCount = () => FakeWebSocket.all.length

beforeEach(() => {
  // Only the timers: the fake API needs the rest to be real.
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  resetSession()
  startSession('token-1')
})
afterEach(() => vi.useRealTimers())

describe('connectToBoard', () => {
  it('sends the token as the first message, and never in the address', () => {
    connect()
    const socket = FakeWebSocket.last()
    expect(socket.url).toBe('ws://localhost:3000/api/v1/boards/b1/ws')

    socket.open()

    expect(socket.sent).toEqual([{ token: 'token-1' }])
  })

  it('passes on "ready" and the events, but not the pings', () => {
    const { onReady, onEvent } = connect()
    const socket = FakeWebSocket.last()
    const event = {
      event: 'card.created',
      board_id: 'b1',
      payload: {},
    } as const

    socket.message({ type: 'ready' })
    socket.message({ type: 'ping' })
    socket.message(event)

    expect(onReady).toHaveBeenCalledTimes(1)
    expect(onEvent.mock.calls).toEqual([[event]])
  })

  it('tries again after 1, 2, 4... seconds, and at most 30', () => {
    const { onLost } = connect()

    for (const seconds of [1, 2, 4, 8, 16, 30, 30]) {
      const before = openedCount()
      FakeWebSocket.last().closeWith(CONNECTION_LOST)
      vi.advanceTimersByTime(seconds * 1000 - 1)
      expect(openedCount()).toBe(before)
      vi.advanceTimersByTime(1)
      expect(openedCount()).toBe(before + 1)
    }
    expect(onLost).toHaveBeenCalledTimes(7)
  })

  it('starts at 1 second again after a good connection', () => {
    connect()
    FakeWebSocket.last().closeWith(CONNECTION_LOST)
    vi.advanceTimersByTime(1000)
    FakeWebSocket.last().closeWith(CONNECTION_LOST)
    vi.advanceTimersByTime(2000)
    FakeWebSocket.last().message({ type: 'ready' })

    FakeWebSocket.last().closeWith(CONNECTION_LOST)
    vi.advanceTimersByTime(1000)

    expect(openedCount()).toBe(4)
  })

  it('stays connected while pings arrive, and gives up on a silent connection', () => {
    const { onLost } = connect()
    const socket = FakeWebSocket.last()
    for (let i = 0; i < 4; i++) {
      vi.advanceTimersByTime(25_000)
      socket.message({ type: 'ping' })
    }
    expect(onLost).not.toHaveBeenCalled()

    vi.advanceTimersByTime(40_000)

    expect(onLost).toHaveBeenCalledTimes(1)
    expect(socket.isClosedByPage).toBe(true)
    vi.advanceTimersByTime(1000)
    expect(openedCount()).toBe(2)
  })

  it('stops when the board is gone', () => {
    const { onGone, onLost } = connect()

    FakeWebSocket.last().closeWith(4404)
    vi.advanceTimersByTime(60_000)

    expect(onGone).toHaveBeenCalledTimes(1)
    expect(onLost).not.toHaveBeenCalled()
    expect(openedCount()).toBe(1)
  })

  it('stops for good when the page is left, also while waiting to try again', () => {
    const first = connect()
    first.stop()
    expect(FakeWebSocket.last().isClosedByPage).toBe(true)

    const second = connect()
    FakeWebSocket.last().closeWith(CONNECTION_LOST)
    second.stop()
    vi.advanceTimersByTime(60_000)

    expect(openedCount()).toBe(2)
  })

  it('renews an expired token and connects with the new one', async () => {
    server.use(
      http.post('/api/v1/auth/refresh', () =>
        HttpResponse.json({ access_token: 'token-2', token_type: 'bearer' }),
      ),
    )
    const { onLost } = connect()

    FakeWebSocket.last().closeWith(4401)
    await vi.waitFor(() =>
      expect(useSessionStore.getState().accessToken).toBe('token-2'),
    )
    // waitFor also moves the fake clock forward.
    await vi.waitFor(() => expect(openedCount()).toBe(2))
    FakeWebSocket.last().open()

    expect(FakeWebSocket.last().sent).toEqual([{ token: 'token-2' }])
    // The user does not need to know.
    expect(onLost).not.toHaveBeenCalled()
  })

  it.each([
    [4401, 401, 'unauthorized'],
    [4403, 403, 'account_disabled'],
  ])(
    'ends the session when the API refuses it (%i)',
    async (closeCode, status, code) => {
      server.use(
        http.post('/api/v1/auth/refresh', () =>
          HttpResponse.json({ error: { code, message: 'No.' } }, { status }),
        ),
      )
      connect()

      FakeWebSocket.last().closeWith(closeCode)
      await vi.waitFor(() =>
        expect(useSessionStore.getState().status).toBe('logged-out'),
      )
      vi.advanceTimersByTime(60_000)

      expect(openedCount()).toBe(1)
    },
  )

  it('keeps trying when the API cannot be reached to renew the token', async () => {
    server.use(http.post('/api/v1/auth/refresh', () => HttpResponse.error()))
    const { onLost } = connect()

    FakeWebSocket.last().closeWith(4401)
    await vi.waitFor(() => expect(onLost).toHaveBeenCalledTimes(1))
    vi.advanceTimersByTime(1000)

    expect(openedCount()).toBe(2)
  })
})
