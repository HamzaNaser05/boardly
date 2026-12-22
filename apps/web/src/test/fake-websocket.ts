// A WebSocket without a server. setup.ts puts it in place of the real one, so no page test
// opens a real connection. A test plays the API: `FakeWebSocket.last().message(...)`.
import type { components } from '@/lib/api-types'

type LiveMessage =
  | Pick<components['schemas']['BoardEvent'], 'event' | 'board_id' | 'payload'>
  | components['schemas']['LiveControl']

export class FakeWebSocket {
  // Every connection opened in this test, the newest last.
  static all: FakeWebSocket[] = []

  static last(): FakeWebSocket {
    const socket = FakeWebSocket.all.at(-1)
    if (!socket) throw new Error('No WebSocket was opened.')
    return socket
  }

  onopen: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  readonly sent: unknown[] = []
  isClosedByPage = false
  readonly url: string

  constructor(url: string) {
    this.url = url
    FakeWebSocket.all.push(this)
  }

  // --- What the page calls ---

  send(text: string) {
    this.sent.push(JSON.parse(text))
  }

  close() {
    this.isClosedByPage = true
  }

  // --- What the test calls, to play the API ---

  open() {
    this.onopen?.()
  }

  message(message: LiveMessage) {
    this.onmessage?.({ data: JSON.stringify(message) })
  }

  closeWith(code: number) {
    this.onclose?.({ code })
  }
}
