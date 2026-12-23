// A fake API for the page tests (MSW). The page calls fetch as usual, and MSW answers
// instead of a real server. Each test says what the "API" answers with server.use(...).
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll } from 'vitest'

export const server = setupServer(
  // Every open card window asks for its comments. No comments, unless a test says otherwise.
  http.get('/api/v1/boards/:boardId/cards/:cardId/comments', () =>
    HttpResponse.json({ comments: [], has_more: false }),
  ),
)

// Call once at the top of a test file that uses the fake API.
export function startFakeApi() {
  // A request nobody planned for fails the test, so nothing slips through unnoticed.
  beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
  afterEach(() => server.resetHandlers())
  afterAll(() => server.close())
}
