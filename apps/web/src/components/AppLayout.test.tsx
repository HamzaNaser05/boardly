// @vitest-environment jsdom
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { RequireAuth } from '@/features/auth/RouteGuards'
import { getAccessToken, startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import { AppLayout } from './AppLayout'

startFakeApi()

// The same shape as router.tsx: the header only for logged-in users.
function renderApp() {
  return renderWithQuery(
    <MemoryRouter initialEntries={['/boards']}>
      <Routes>
        <Route path="/login" element={<p>Log in page</p>} />
        <Route element={<RequireAuth />}>
          <Route element={<AppLayout />}>
            <Route path="/boards" element={<p>Boards page</p>} />
          </Route>
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
  server.use(
    http.get('/api/v1/users/me', () =>
      HttpResponse.json({
        id: '2f9a2867-5383-416d-bbb1-4cc38ec66550',
        email: 'hamza@example.com',
        display_name: 'Hamza Naser',
        is_verified: false,
        created_at: '2026-12-20T09:00:00Z',
        permissions: [],
      }),
    ),
  )
})

describe('AppLayout header', () => {
  it("shows the user's name and initials", async () => {
    renderApp()

    expect(await screen.findByText('HN')).toBeTruthy()
    expect(screen.getByRole('img', { name: 'Hamza Naser' })).toBeTruthy()
  })
})

describe('logo', () => {
  it('is a link to the boards page', async () => {
    renderApp()

    const link = await screen.findByRole('link', { name: 'Boardly' })
    expect(link.getAttribute('href')).toBe('/boards')
  })
})

describe('verify email banner', () => {
  it('is shown to a user who is not verified, with a link to Settings', async () => {
    renderApp()

    expect(await screen.findByText(/Your email is not verified/)).toBeTruthy()
    const link = screen.getByRole('link', { name: 'Verify account' })
    expect(link.getAttribute('href')).toBe('/settings')
  })

  it('is not shown to a verified user', async () => {
    server.use(
      http.get('/api/v1/users/me', () =>
        HttpResponse.json({
          id: '2f9a2867-5383-416d-bbb1-4cc38ec66550',
          email: 'hamza@example.com',
          display_name: 'Hamza Naser',
          is_verified: true,
          created_at: '2026-12-20T09:00:00Z',
          permissions: [],
        }),
      ),
    )
    renderApp()

    // Wait until the user has loaded, so "no banner" is not just "not loaded yet".
    await screen.findByText('HN')
    expect(screen.queryByText(/Your email is not verified/)).toBeNull()
  })

  it('has a link to Settings in the header', async () => {
    renderApp()

    const link = await screen.findByRole('link', { name: 'Settings' })
    expect(link.getAttribute('href')).toBe('/settings')
  })
})

describe('admin link', () => {
  function logInWith(permissions: string[]) {
    server.use(
      http.get('/api/v1/users/me', () =>
        HttpResponse.json({
          id: '2f9a2867-5383-416d-bbb1-4cc38ec66550',
          email: 'hamza@example.com',
          display_name: 'Hamza Naser',
          is_verified: true,
          created_at: '2026-12-20T09:00:00Z',
          permissions,
        }),
      ),
    )
  }

  it.each(['user.view', 'group.view'])('shows with %s', async (permission) => {
    logInWith(['board.create', permission])
    renderApp()

    const link = await screen.findByRole('link', { name: 'Admin' })
    expect(link.getAttribute('href')).toBe('/admin')
  })

  it('does not show for anybody else', async () => {
    logInWith(['board.create'])
    renderApp()

    // Wait until the user has loaded, so "no link" is not just "not loaded yet".
    await screen.findByText('HN')
    expect(screen.queryByRole('link', { name: 'Admin' })).toBeNull()
  })
})

describe('log out', () => {
  it('asks "Are you sure?" and does nothing until the user confirms', async () => {
    let logOutCalls = 0
    server.use(
      http.post('/api/v1/auth/logout', () => {
        logOutCalls += 1
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const user = userEvent.setup()
    renderApp()

    await user.click(await screen.findByRole('button', { name: 'Log out' }))

    expect(
      await screen.findByText('Are you sure you want to log out?'),
    ).toBeTruthy()
    expect(logOutCalls).toBe(0)
    expect(getAccessToken()).toBe('token-123')
  })

  it('stays logged in when the user presses Cancel', async () => {
    let logOutCalls = 0
    server.use(
      http.post('/api/v1/auth/logout', () => {
        logOutCalls += 1
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const user = userEvent.setup()
    renderApp()

    await user.click(await screen.findByRole('button', { name: 'Log out' }))
    await user.click(await screen.findByRole('button', { name: 'Cancel' }))

    expect(screen.queryByText('Are you sure you want to log out?')).toBeNull()
    expect(logOutCalls).toBe(0)
    expect(getAccessToken()).toBe('token-123')
  })

  it('logs out after the user confirms', async () => {
    let logOutCalls = 0
    server.use(
      http.post('/api/v1/auth/logout', () => {
        logOutCalls += 1
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const user = userEvent.setup()
    renderApp()

    await user.click(await screen.findByRole('button', { name: 'Log out' }))
    // The dialog has its own "Log out" button: the one in the dialog is the one on top.
    await user.click(await screen.findByRole('button', { name: 'Log out' }))

    await screen.findByText('Log in page')
    expect(logOutCalls).toBe(1)
    expect(getAccessToken()).toBeNull()
  })

  it('stays logged in and says so when the API cannot be reached', async () => {
    server.use(http.post('/api/v1/auth/logout', () => HttpResponse.error()))
    const user = userEvent.setup()
    renderApp()

    await user.click(await screen.findByRole('button', { name: 'Log out' }))
    await user.click(await screen.findByRole('button', { name: 'Log out' }))

    expect((await screen.findByRole('alert')).textContent).toContain(
      'Cannot reach the server',
    )
    expect(getAccessToken()).toBe('token-123')
  })
})
