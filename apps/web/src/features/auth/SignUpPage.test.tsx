// @vitest-environment jsdom
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it } from 'vitest'

import { getAccessToken } from '@/lib/session-store'
import { renderPage } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import { SignUpPage } from './SignUpPage'

startFakeApi()

beforeEach(() => {
  resetSession()
})

const USER = {
  id: '2f9a2867-5383-416d-bbb1-4cc38ec66550',
  email: 'hamza@example.com',
  display_name: 'Hamza Naser',
  is_verified: false,
  created_at: '2026-12-20T09:00:00Z',
}

async function fillAndSubmit(values: {
  name?: string
  email?: string
  password?: string
}) {
  const user = userEvent.setup()
  if (values.name)
    await user.type(screen.getByLabelText('Display name'), values.name)
  if (values.email)
    await user.type(screen.getByLabelText('Email'), values.email)
  if (values.password)
    await user.type(screen.getByLabelText('Password'), values.password)
  await user.click(screen.getByRole('button', { name: 'Create account' }))
}

describe('SignUpPage', () => {
  it('shows the form, the password hint and a link to log in', () => {
    renderPage(<SignUpPage />, '/sign-up')

    expect(screen.getByLabelText('Display name')).toBeTruthy()
    expect(screen.getByLabelText('Email')).toBeTruthy()
    expect(screen.getByLabelText('Password')).toBeTruthy()
    expect(screen.getByText('At least 8 characters.')).toBeTruthy()
    // Two links: the tab at the top and the sentence under the form.
    const logInLinks = screen.getAllByRole('link', { name: 'Log in' })
    expect(logInLinks.map((link) => link.getAttribute('href'))).toEqual([
      '/login',
      '/login',
    ])
  })

  it('shows a message for each wrong field and does not call the API', async () => {
    // No handler is set: if the page called the API, the test would fail.
    renderPage(<SignUpPage />, '/sign-up')

    await fillAndSubmit({ name: '   ', email: 'nope', password: 'short' })

    expect(await screen.findByText('Enter your name.')).toBeTruthy()
    expect(screen.getByText('Enter a valid email address.')).toBeTruthy()
    expect(screen.getByText('Use at least 8 characters.')).toBeTruthy()
  })

  it('creates the account, logs in and opens the boards', async () => {
    const calls: string[] = []
    let signUpBody: unknown
    let logInBody: unknown
    server.use(
      http.post('/api/v1/auth/sign-up', async ({ request }) => {
        calls.push('sign-up')
        signUpBody = await request.json()
        return HttpResponse.json(USER, { status: 201 })
      }),
      http.post('/api/v1/auth/login', async ({ request }) => {
        calls.push('login')
        logInBody = await request.json()
        return HttpResponse.json({
          access_token: 'token-123',
          token_type: 'bearer',
          expires_in: 900,
        })
      }),
    )
    renderPage(<SignUpPage />, '/sign-up')

    await fillAndSubmit({
      name: ' Hamza Naser ',
      email: 'hamza@example.com',
      password: 'correct horse',
    })

    expect(await screen.findByText('Boards page')).toBeTruthy()
    expect(calls).toEqual(['sign-up', 'login'])
    expect(signUpBody).toEqual({
      email: 'hamza@example.com',
      display_name: 'Hamza Naser',
      password: 'correct horse',
    })
    expect(logInBody).toEqual({
      email: 'hamza@example.com',
      password: 'correct horse',
    })
    expect(getAccessToken()).toBe('token-123')
  })

  it('tells the user when the email already has an account', async () => {
    server.use(
      http.post('/api/v1/auth/sign-up', () =>
        HttpResponse.json(
          {
            error: {
              code: 'email_taken',
              message: 'Email taken.',
              details: null,
              request_id: 'req-1',
            },
          },
          { status: 409 },
        ),
      ),
    )
    renderPage(<SignUpPage />, '/sign-up')

    await fillAndSubmit({
      name: 'Hamza Naser',
      email: 'hamza@example.com',
      password: 'correct horse',
    })

    expect((await screen.findByRole('alert')).textContent).toBe(
      'This email already has an account. Try logging in instead.',
    )
    expect(getAccessToken()).toBeNull()
  })
})
