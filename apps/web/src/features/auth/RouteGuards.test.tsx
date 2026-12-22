// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { endSession, startSession } from '@/lib/session-store'
import { resetSession } from '@/test/session'

import type { ReturnState } from './return-to'
import { PublicOnly, RequireAuth } from './RouteGuards'

beforeEach(() => {
  resetSession()
})

// The same shape as router.tsx, with simple pages.
function renderAt(path: string, state?: ReturnState) {
  return render(
    <MemoryRouter initialEntries={[{ pathname: path, state }]}>
      <Routes>
        <Route element={<PublicOnly />}>
          <Route path="/login" element={<p>Log in page</p>} />
        </Route>
        <Route path="/verify-email" element={<p>Verify email page</p>} />
        <Route element={<RequireAuth />}>
          <Route path="/boards" element={<p>Boards page</p>} />
        </Route>
        <Route path="/accept-invitation" element={<p>Invitation page</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('RequireAuth', () => {
  it('shows "Loading..." while the app checks the session', () => {
    renderAt('/boards')

    expect(screen.getByRole('status').textContent).toBe('Loading...')
    expect(screen.queryByText('Boards page')).toBeNull()
    expect(screen.queryByText('Log in page')).toBeNull()
  })

  it('sends a logged-out user to the log-in page', () => {
    endSession()

    renderAt('/boards')

    expect(screen.getByText('Log in page')).toBeTruthy()
  })

  it('shows the page to a logged-in user', () => {
    startSession('token')

    renderAt('/boards')

    expect(screen.getByText('Boards page')).toBeTruthy()
  })
})

describe('PublicOnly', () => {
  it('shows the log-in page to a logged-out user', () => {
    endSession()

    renderAt('/login')

    expect(screen.getByText('Log in page')).toBeTruthy()
  })

  it('sends a logged-in user to the boards', () => {
    startSession('token')

    renderAt('/login')

    expect(screen.getByText('Boards page')).toBeTruthy()
  })

  it('sends them back to the invitation they came from', () => {
    startSession('token')

    renderAt('/login', { returnTo: '/accept-invitation' })

    expect(screen.getByText('Invitation page')).toBeTruthy()
  })

  it('shows "Loading..." instead of a flash of the log-in page', () => {
    renderAt('/login')

    expect(screen.getByRole('status').textContent).toBe('Loading...')
  })
})

describe('the email verification page', () => {
  it('is open to everyone, logged in or not', () => {
    startSession('token')
    const { unmount } = renderAt('/verify-email')
    expect(screen.getByText('Verify email page')).toBeTruthy()
    unmount()

    endSession()
    renderAt('/verify-email')
    expect(screen.getByText('Verify email page')).toBeTruthy()
  })
})
