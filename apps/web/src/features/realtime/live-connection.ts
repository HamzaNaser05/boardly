// The WebSocket of one board: it connects, and connects again by itself when the connection is
// lost (FR-RT-09, NFR-RT-03). It knows nothing about React or about what is on the screen: it
// tells its owner what happened. The messages and close codes are described in docs/api.md.
import { API_PREFIX, renewToken } from '@/lib/api-client'
import type { components } from '@/lib/api-types'
import { getAccessToken } from '@/lib/session-store'

export type BoardEvent = components['schemas']['BoardEvent']
type LiveControl = components['schemas']['LiveControl']

// 4000 + the HTTP status that a normal endpoint would answer.
const CLOSE_UNAUTHORIZED = 4401
const CLOSE_FORBIDDEN = 4403
const CLOSE_NOT_FOUND = 4404

// Wait 1, 2, 4... seconds before trying again, and never more than 30.
const FIRST_RETRY_MS = 1_000
const MAX_RETRY_MS = 30_000
// The API sends a ping every 25 seconds. If we hear nothing for longer than this, the
// connection is dead, even if the browser has not noticed (for example when Wi-Fi drops).
const MAX_SILENCE_MS = 40_000

type LiveHandlers = {
  // We are listening now. Everything loaded before this moment may be old.
  onReady: () => void
  onEvent: (event: BoardEvent) => void
  // The connection is lost. We are already trying to get it back.
  onLost: () => void
  // The board does not exist any more, or the user may not see it. We stopped trying.
  onGone: () => void
}

// Returns a function that ends the connection for good.
export function connectToBoard(
  boardId: string,
  handlers: LiveHandlers,
): () => void {
  let socket: WebSocket | null = null
  let failedTries = 0
  let isStopped = false
  // Only one of these is needed at a time: while connected, "nothing heard for too long", and
  // while not connected, "time to try again".
  let timer: ReturnType<typeof setTimeout> | undefined

  // Leaves the current connection. We do not wait for its "close" event: on a dead connection
  // it can take a long time to come.
  const drop = () => {
    clearTimeout(timer)
    if (!socket) return
    socket.onopen = socket.onmessage = socket.onclose = null
    socket.close()
    socket = null
  }

  const tryAgainLater = () => {
    if (isStopped) return
    const wait = Math.min(FIRST_RETRY_MS * 2 ** failedTries, MAX_RETRY_MS)
    failedTries += 1
    timer = setTimeout(connect, wait)
  }

  const lose = () => {
    drop()
    handlers.onLost()
    tryAgainLater()
  }

  const expectMessage = () => {
    clearTimeout(timer)
    timer = setTimeout(lose, MAX_SILENCE_MS)
  }

  const renewTokenAndTryAgain = async (tokenUsed: string | null) => {
    try {
      // If the session is over, the app shows the log-in page by itself.
      if (!(await renewToken(tokenUsed))) return
    } catch {
      // The API cannot be reached now.
      if (!isStopped) handlers.onLost()
    }
    tryAgainLater()
  }

  function connect() {
    const token = getAccessToken()
    socket = new WebSocket(liveUrl(boardId))
    expectMessage()

    socket.onopen = () => socket?.send(JSON.stringify({ token }))

    socket.onmessage = ({ data }: MessageEvent<string>) => {
      expectMessage()
      const message = JSON.parse(data) as BoardEvent | LiveControl
      if ('event' in message) {
        handlers.onEvent(message)
      } else if (message.type === 'ready') {
        failedTries = 0
        handlers.onReady()
      }
      // A ping needs no answer: hearing it is enough.
    }

    // Also called when the connection could not be opened at all.
    socket.onclose = ({ code }) => {
      if (code === CLOSE_NOT_FOUND) {
        drop()
        handlers.onGone()
      } else if (code === CLOSE_UNAUTHORIZED || code === CLOSE_FORBIDDEN) {
        drop()
        void renewTokenAndTryAgain(token)
      } else {
        lose()
      }
    }
  }

  connect()

  return () => {
    isStopped = true
    drop()
  }
}

// A WebSocket address starts with ws: or, on an https page, with wss:.
function liveUrl(boardId: string): string {
  const url = new URL(
    `${API_PREFIX}/boards/${boardId}/ws`,
    window.location.href,
  )
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  return url.href
}
