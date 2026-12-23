// Runs before every test file (set in vite.config.ts).
// Testing Library does not clean up the page between tests by itself here, so we do it.
import { cleanup } from '@testing-library/react'
import { toast } from 'sonner'
import { afterEach, beforeEach, vi } from 'vitest'

import { FakeWebSocket } from './fake-websocket'

beforeEach(() => {
  FakeWebSocket.all = []
  vi.stubGlobal('WebSocket', FakeWebSocket)
})

afterEach(() => {
  cleanup()
  // Toasts are kept outside the page, so one test's toast would show in the next test.
  toast.dismiss()
})

// jsdom (the fake browser used by the page tests) lacks a few functions that Radix dropdowns
// call. Empty versions are enough: the tests only need the dropdown to open and close.
// The check keeps the tests that run without jsdom (no `window`) working.
if (typeof window !== 'undefined') {
  window.HTMLElement.prototype.hasPointerCapture = () => false
  window.HTMLElement.prototype.setPointerCapture = () => undefined
  window.HTMLElement.prototype.releasePointerCapture = () => undefined
  window.HTMLElement.prototype.scrollIntoView = () => undefined
  // A checkbox inside a form watches its own size, which is always 0 in jsdom.
  window.ResizeObserver = class {
    observe = () => undefined
    unobserve = () => undefined
    disconnect = () => undefined
  }
}
