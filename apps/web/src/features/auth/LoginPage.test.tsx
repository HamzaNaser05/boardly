// @vitest-environment jsdom
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it } from 'vitest'

import { getAccessToken } from '@/lib/session-store'
import { renderPage } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import { LoginPage } from './LoginPage'

startFakeApi()

beforeEach(() => {
  resetSession()
})

function errorBody(code: string, message: string) {
  return { error: { code, message, details: null, request_id: 'req-1' } }
}

async function fillAndSubmit(email: string, password: string) {
  const user = userEvent.setup()
  if (email) await user.type(screen.getByLabelText('Email'), email)
  if (password) await user.type(screen.getByLabelText('Password'), password)
  await user.click(screen.getByRole('button', { name: 'Log in' }))
}

describe('LoginPage', () => {
  it('shows the form and a link to sign up', () => {
    renderPage(<LoginPage />, '/login')

    expect(screen.getByLabelText('Email')).toBeTruthy()
    expect(screen.getByLabelText('Password')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Log in' })).toBeTruthy()
    expect(
      screen.getByRole('link', { name: 'Create an account' }),
    ).toHaveProperty('pathname', '/sign-up')
  })

  it('asks for an email and a password before calling the API', async () => {
    // No handler is set: if the page called the API, the test would fail.
    renderPage(<LoginPage />, '/login')

    await fillAndSubmit('', '')

    expect(await screen.findByText('Enter a valid email address.')).toBeTruthy()
    expect(screen.getByText('Enter your password.')).toBeTruthy()
  })

  it('rejects an email without an @', async () => {
    renderPage(<LoginPage />, '/login')

    await fillAndSubmit('not-an-email', 'secret')

    expect(await screen.findByText('Enter a valid email address.')).toBeTruthy()
  })

  it('stores the token and opens the boards after a good log-in', async () => {
    let sentBody: unknown
    server.use(
      http.post('/api/v1/auth/login', async ({ request }) => {
        sentBody = await request.json()
        return HttpResponse.json({
          access_token: 'token-123',
          token_type: 'bearer',
          expires_in: 900,
        })
      }),
    )
    renderPage(<LoginPage />, '/login')

    await fillAndSubmit(' hamza@example.com ', 'correct horse')

    expect(await screen.findByText('Boards page')).toBeTruthy()
    expect(getAccessToken()).toBe('token-123')
    // The spaces around the email were removed.
    expect(sentBody).toEqual({
      email: 'hamza@example.com',
      password: 'correct horse',
    })
  })

  it('shows "Wrong email or password." and stores no token', async () => {
    server.use(
      http.post('/api/v1/auth/login', () =>
        HttpResponse.json(
          errorBody('invalid_credentials', 'Invalid email or password.'),
          { status: 401 },
        ),
      ),
    )
    renderPage(<LoginPage />, '/login')

    await fillAndSubmit('hamza@example.com', 'wrong password')

    expect((await screen.findByRole('alert')).textContent).toBe(
      'Wrong email or password.',
    )
    expect(getAccessToken()).toBeNull()
  })

  it('shows a message for a disabled account', async () => {
    server.use(
      http.post('/api/v1/auth/login', () =>
        HttpResponse.json(errorBody('account_disabled', 'Disabled.'), {
          status: 403,
        }),
      ),
    )
    renderPage(<LoginPage />, '/login')

    await fillAndSubmit('hamza@example.com', 'correct horse')

    expect((await screen.findByRole('alert')).textContent).toBe(
      'This account has been disabled.',
    )
  })

  it('says how long to wait after too many attempts', async () => {
    const message = 'Too many attempts. Please try again in 40 seconds.'
    server.use(
      http.post('/api/v1/auth/login', () =>
        HttpResponse.json(errorBody('too_many_requests', message), {
          status: 429,
        }),
      ),
    )
    renderPage(<LoginPage />, '/login')

    await fillAndSubmit('hamza@example.com', 'correct horse')

    expect((await screen.findByRole('alert')).textContent).toBe(message)
  })

  it('shows a clear message when the server cannot be reached', async () => {
    server.use(http.post('/api/v1/auth/login', () => HttpResponse.error()))
    renderPage(<LoginPage />, '/login')

    await fillAndSubmit('hamza@example.com', 'correct horse')

    expect((await screen.findByRole('alert')).textContent).toContain(
      'Cannot reach the server',
    )
  })

  it('disables the button while it waits for the API', async () => {
    let answer: () => void = () => {}
    server.use(
      http.post('/api/v1/auth/login', async () => {
        await new Promise<void>((resolve) => {
          answer = resolve
        })
        return HttpResponse.json(
          errorBody('invalid_credentials', 'Invalid email or password.'),
          { status: 401 },
        )
      }),
    )
    renderPage(<LoginPage />, '/login')

    await fillAndSubmit('hamza@example.com', 'correct horse')

    const button = await screen.findByRole('button', { name: 'Logging in...' })
    expect(button).toHaveProperty('disabled', true)

    answer()
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Log in' })).toHaveProperty(
        'disabled',
        false,
      ),
    )
  })
})
