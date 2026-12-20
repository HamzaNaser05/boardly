// @vitest-environment jsdom
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import { VerifyEmailBanner } from './VerifyEmailBanner'
import { VerifyEmailPage } from './VerifyEmailPage'

startFakeApi()

function renderLink(path: string) {
  return renderWithQuery(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/login" element={<p>Log in page</p>} />
        <Route path="/boards" element={<p>Boards page</p>} />
        <Route path="/settings" element={<p>Settings page</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

// A fake API that records the tokens it was asked to verify.
function answerVerify(answer: () => Response) {
  const tokens: string[] = []
  server.use(
    http.post('/api/v1/auth/verify-email', async ({ request }) => {
      const body = (await request.json()) as { token: string }
      tokens.push(body.token)
      return answer()
    }),
  )
  return tokens
}

const BAD_LINK = HttpResponse.json(
  {
    error: {
      code: 'invalid_token',
      message: 'This link is invalid or has expired. Please ask for a new one.',
      details: null,
      request_id: 'req-1',
    },
  },
  { status: 400 },
)

beforeEach(() => {
  resetSession()
})

describe('VerifyEmailPage', () => {
  it('sends the token from the link and says the account is verified', async () => {
    const tokens = answerVerify(() => new HttpResponse(null, { status: 204 }))
    renderLink('/verify-email?token=abc123')

    expect(await screen.findByText('Your account is verified')).toBeTruthy()
    expect(tokens).toEqual(['abc123'])
  })

  it('makes the "not verified" banner disappear for a logged-in user', async () => {
    startSession('token-123')
    let verified = false
    let showBanner = () => {}
    const bannerShown = new Promise<void>((resolve) => {
      showBanner = resolve
    })
    server.use(
      http.get('/api/v1/users/me', () =>
        HttpResponse.json({
          id: '2f9a2867-5383-416d-bbb1-4cc38ec66550',
          email: 'hamza@example.com',
          display_name: 'Hamza Naser',
          is_verified: verified,
          created_at: '2026-12-20T09:00:00Z',
        }),
      ),
      http.post('/api/v1/auth/verify-email', async () => {
        // Wait until the banner is on screen, so the test does not depend on timing.
        await bannerShown
        verified = true
        return new HttpResponse(null, { status: 204 })
      }),
    )
    // The banner sits next to the page, as it does in the app (inside the header frame).
    renderWithQuery(
      <MemoryRouter initialEntries={['/verify-email?token=abc123']}>
        <VerifyEmailBanner />
        <Routes>
          <Route path="/verify-email" element={<VerifyEmailPage />} />
        </Routes>
      </MemoryRouter>,
    )

    await screen.findByText(/Your email is not verified/)
    showBanner()

    expect(await screen.findByText('Your account is verified')).toBeTruthy()
    await waitFor(() =>
      expect(screen.queryByText(/Your email is not verified/)).toBeNull(),
    )
  })

  it('offers "Log in" when the user is not logged in', async () => {
    answerVerify(() => new HttpResponse(null, { status: 204 }))
    renderLink('/verify-email?token=abc123')

    const link = await screen.findByRole('link', { name: 'Log in' })
    expect(link.getAttribute('href')).toBe('/login')
  })

  it('offers "Go to my boards" when the user is logged in', async () => {
    startSession('token-123')
    answerVerify(() => new HttpResponse(null, { status: 204 }))
    renderLink('/verify-email?token=abc123')

    const link = await screen.findByRole('link', { name: 'Go to my boards' })
    expect(link.getAttribute('href')).toBe('/boards')
  })

  it('says the link does not work when the API refuses the token', async () => {
    answerVerify(() => BAD_LINK.clone())
    renderLink('/verify-email?token=used-already')

    expect(await screen.findByText('This link does not work')).toBeTruthy()
    expect((await screen.findByRole('alert')).textContent).toContain(
      'invalid or has expired',
    )
  })

  it('points a logged-in user to Settings to ask for a new link', async () => {
    startSession('token-123')
    answerVerify(() => BAD_LINK.clone())
    renderLink('/verify-email?token=used-already')

    const link = await screen.findByRole('link', { name: 'Go to Settings' })
    expect(link.getAttribute('href')).toBe('/settings')
  })

  it('does not call the API when the link has no token', async () => {
    // No handler is set: a call would fail the test (unhandled request).
    renderLink('/verify-email')

    expect(await screen.findByText('This link does not work')).toBeTruthy()
  })

  it('lets the user try again when the server cannot be reached', async () => {
    let calls = 0
    server.use(
      http.post('/api/v1/auth/verify-email', () => {
        calls += 1
        return calls === 1
          ? HttpResponse.error()
          : new HttpResponse(null, { status: 204 })
      }),
    )
    const user = userEvent.setup()
    renderLink('/verify-email?token=abc123')

    expect((await screen.findByRole('alert')).textContent).toContain(
      'Cannot reach the server',
    )
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('Your account is verified')).toBeTruthy()
    expect(calls).toBe(2)
  })
})
