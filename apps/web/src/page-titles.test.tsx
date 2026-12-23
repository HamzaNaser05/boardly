// @vitest-environment jsdom
// The name of the browser tab on every page, with the real addresses of the app (router.tsx).
// The names of a board and a card are tested in BoardPage, card-window and live-board.
import { act, cleanup, screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { RouterProvider } from 'react-router'
import { beforeEach, expect, it } from 'vitest'

import { startSession, useSessionStore } from '@/lib/session-store'
import { router } from '@/router'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

startFakeApi()

function logInWith(...permissions: string[]) {
  startSession('token-123')
  server.use(
    http.get('/api/v1/users/me', () =>
      HttpResponse.json({
        id: 'ada',
        email: 'ada@example.com',
        display_name: 'Ada',
        is_verified: true,
        permissions,
      }),
    ),
  )
}

async function open(path: string) {
  await act(() => router.navigate(path))
  renderWithQuery(<RouterProvider router={router} />)
}

beforeEach(() => {
  resetSession()
  // What is on the pages does not matter here.
  server.use(http.get('/api/v1/*', () => HttpResponse.error()))
})

it.each([
  ['/login', 'Log in | Boardly'],
  ['/sign-up', 'Sign up | Boardly'],
  ['/verify-email', 'Verify your email | Boardly'],
  ['/accept-invitation', 'Invitation | Boardly'],
  ['/nothing-here', 'Page not found | Boardly'],
])('without a log-in, %s is "%s"', async (path, title) => {
  useSessionStore.setState({ status: 'logged-out' })
  await open(path)
  await waitFor(() => expect(document.title).toBe(title))
})

it.each([
  ['/boards', 'Your boards | Boardly'],
  ['/settings', 'Settings | Boardly'],
])('with a log-in, %s is "%s"', async (path, title) => {
  logInWith()
  await open(path)
  await waitFor(() => expect(document.title).toBe(title))
})

// Each admin page opens with only its own permission.
it.each([
  ['/admin/users', 'Users | Boardly', 'user.view'],
  ['/admin/groups', 'Groups | Boardly', 'group.view'],
  ['/admin/boards', 'Boards | Boardly', 'board.view'],
  ['/admin/activity', 'Activity log | Boardly', 'activity.read'],
])('%s is "%s" for somebody with %s', async (path, title, permission) => {
  logInWith(permission)
  await open(path)
  await waitFor(() => expect(document.title).toBe(title))
})

it('does not name an admin page that the user may not open', async () => {
  logInWith()
  await open('/admin/users')
  expect(await screen.findByText('No access')).toBeTruthy()
  expect(document.title).toBe('No access | Boardly')
})

it('changes from page to page, and never keeps an old name', async () => {
  logInWith()
  await open('/settings')
  await waitFor(() => expect(document.title).toBe('Settings | Boardly'))
  await act(() => router.navigate('/boards'))
  expect(document.title).toBe('Your boards | Boardly')
  // This board cannot be loaded, so it has no name.
  await act(() => router.navigate('/boards/some-board'))
  expect(document.title).toBe('Boardly')
})

it('takes its name away when a page closes', async () => {
  logInWith()
  await open('/settings')
  await waitFor(() => expect(document.title).toBe('Settings | Boardly'))
  cleanup()
  expect(document.title).toBe('Boardly')
})
