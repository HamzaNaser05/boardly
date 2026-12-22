// @vitest-environment jsdom
// The link in the invitation email, from every starting point (FR-COL-05).
import { act, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { LoginPage } from '@/features/auth/LoginPage'
import { PublicOnly } from '@/features/auth/RouteGuards'
import { SignUpPage } from '@/features/auth/SignUpPage'
import { endSession, startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import { AcceptInvitationPage } from './AcceptInvitationPage'

startFakeApi()

const LINK = '/accept-invitation?token=secret-1'
const BOARD_ID = '11111111-1111-4111-8111-111111111111'

let isVerified: boolean
let calls: string[]
// When set, the API refuses to accept with this answer.
let refusal: { status: number; code: string; message: string } | null

beforeEach(() => {
  resetSession()
  isVerified = true
  calls = []
  refusal = null
  const token = { access_token: 't', token_type: 'bearer', expires_in: 900 }
  server.use(
    http.get('/api/v1/users/me', () =>
      HttpResponse.json({
        id: 'sara',
        email: 'sara@example.com',
        display_name: 'Sara Ali',
        is_verified: isVerified,
      }),
    ),
    http.post('/api/v1/auth/login', () => HttpResponse.json(token)),
    http.post('/api/v1/auth/sign-up', () => {
      isVerified = false
      return HttpResponse.json({}, { status: 201 })
    }),
    http.post('/api/v1/auth/logout', () => {
      calls.push('log out')
      return new HttpResponse(null, { status: 204 })
    }),
    http.post('/api/v1/auth/send-verification-email', () => {
      calls.push('send verification')
      return new HttpResponse(null, { status: 204 })
    }),
    http.post('/api/v1/invitations/accept', async ({ request }) => {
      const body = (await request.json()) as { token: string }
      calls.push(`accept ${body.token}`)
      if (refusal) {
        const { status, code, message } = refusal
        return HttpResponse.json(
          { error: { code, message, details: null, request_id: 'r1' } },
          { status },
        )
      }
      return HttpResponse.json({ board_id: BOARD_ID, role: 'editor' })
    }),
  )
})

// With the real log-in and sign-up pages, as in router.tsx.
function openLink(link = LINK) {
  const router = createMemoryRouter(
    [
      { path: '/accept-invitation', element: <AcceptInvitationPage /> },
      {
        element: <PublicOnly />,
        children: [
          { path: '/login', element: <LoginPage /> },
          { path: '/sign-up', element: <SignUpPage /> },
        ],
      },
      { path: '/boards', element: <p>Dashboard</p> },
      { path: '/boards/:boardId', element: <p>The board</p> },
    ],
    { initialEntries: ['/boards', link], initialIndex: 1 },
  )
  renderWithQuery(<RouterProvider router={router} />)
  return { router, user: userEvent.setup() }
}

type User = ReturnType<typeof userEvent.setup>

async function fillLogIn(user: User) {
  await user.type(await screen.findByLabelText('Email'), 'sara@example.com')
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Log in' }))
}

const acceptButton = () =>
  screen.findByRole('button', { name: 'Accept invitation' })

describe('someone who is not logged in', () => {
  it('comes back to the invitation after logging in, then joins', async () => {
    endSession()
    const { router, user } = openLink()

    await user.click(screen.getByRole('link', { name: 'Log in' }))
    // The secret token is not copied into the address of the log-in page.
    expect(router.state.location.search).toBe('')
    await fillLogIn(user)

    expect(
      await screen.findByText('You are logged in as sara@example.com.'),
    ).toBeTruthy()
    // Nothing happens before the click.
    expect(calls).toEqual([])
    await user.click(await acceptButton())
    expect(await screen.findByText('The board')).toBeTruthy()
    expect(calls).toEqual(['accept secret-1'])
  })

  it('comes back after signing up, also when they first chose "Log in"', async () => {
    endSession()
    const { user } = openLink()

    await user.click(screen.getByRole('link', { name: 'Log in' }))
    await user.click(await screen.findByRole('link', { name: 'Sign up' }))
    await user.type(await screen.findByLabelText('Display name'), 'Sara Ali')
    await user.type(screen.getByLabelText('Email'), 'sara@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct horse')
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(await screen.findByText('Verify your email first')).toBeTruthy()
  })

  it('waits while the app checks the session', () => {
    openLink()

    expect(screen.getByRole('status').textContent).toBe('Loading...')
    expect(screen.queryByRole('link', { name: 'Log in' })).toBeNull()
  })
})

describe('someone who is not verified', () => {
  it('gets the email here, and can accept after verifying in another tab', async () => {
    isVerified = false
    startSession('t')
    const { user } = openLink()

    await user.click(
      await screen.findByRole('button', { name: 'Send verification email' }),
    )
    expect(
      await screen.findByText('Email sent. Check your inbox.'),
    ).toBeTruthy()
    expect(calls).toEqual(['send verification'])
    expect(
      screen.queryByRole('button', { name: 'Accept invitation' }),
    ).toBeNull()

    // They verified in another tab, and come back to this one.
    isVerified = true
    act(() => {
      window.dispatchEvent(new Event('visibilitychange'))
    })
    expect(await acceptButton()).toBeTruthy()
  })

  it('can check again after verifying on another device', async () => {
    isVerified = false
    startSession('t')
    const { user } = openLink()
    const check = await screen.findByRole('button', {
      name: 'I have verified it',
    })

    await user.click(check)
    expect(
      await screen.findByText(/^Your email is not verified yet/),
    ).toBeTruthy()

    isVerified = true
    await user.click(check)
    expect(await acceptButton()).toBeTruthy()
  })
})

describe('accepting', () => {
  it('opens the board with a message, and the link is not in the history', async () => {
    startSession('t')
    const { router, user } = openLink()

    await user.dblClick(await acceptButton())

    expect(await screen.findByText('The board')).toBeTruthy()
    expect(router.state.location.pathname).toBe(`/boards/${BOARD_ID}`)
    expect(
      await screen.findByText('You joined the board as Editor.'),
    ).toBeTruthy()
    // A double click sends one call only.
    expect(calls).toEqual(['accept secret-1'])
    await act(() => router.navigate(-1))
    expect(screen.getByText('Dashboard')).toBeTruthy()
  })

  it.each([
    ['without a token', '/accept-invitation'],
    ['with an empty token', '/accept-invitation?token='],
  ])('says that a link %s does not work', (_, link) => {
    startSession('t')
    openLink(link)

    expect(screen.getByText('This invitation does not work')).toBeTruthy()
    expect(calls).toEqual([])
  })

  it('says that an expired or used link does not work', async () => {
    startSession('t')
    refusal = { status: 400, code: 'invalid_token', message: 'Bad link.' }
    const { user } = openLink()

    await user.click(await acceptButton())

    expect(
      await screen.findByText('This invitation does not work'),
    ).toBeTruthy()
  })

  it('lets someone with the wrong account log out and use another one', async () => {
    startSession('t')
    refusal = {
      status: 403,
      code: 'wrong_account',
      message: 'This invitation was sent to another email address.',
    }
    const { user } = openLink()

    await user.click(await acceptButton())
    expect(await screen.findByText(refusal.message)).toBeTruthy()
    // Trying again with this account cannot work.
    expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull()
    await user.click(
      screen.getByRole('button', { name: 'Use another account' }),
    )

    // Still on the invitation, now logged out.
    await user.click(await screen.findByRole('link', { name: 'Log in' }))
    expect(calls).toContain('log out')
    refusal = null
    await fillLogIn(user)
    await user.click(await acceptButton())
    expect(await screen.findByText('The board')).toBeTruthy()
  })

  it('sends someone who is already a member to their boards', async () => {
    startSession('t')
    refusal = {
      status: 409,
      code: 'conflict',
      message: 'You are already a member of this board.',
    }
    const { user } = openLink()

    await user.click(await acceptButton())
    expect(await screen.findByText(refusal.message)).toBeTruthy()
    await user.click(screen.getByRole('link', { name: 'Go to my boards' }))
    expect(await screen.findByText('Dashboard')).toBeTruthy()
  })

  it('can try again after a problem with the server', async () => {
    startSession('t')
    refusal = { status: 500, code: 'internal_error', message: 'Server down.' }
    const { user } = openLink()

    await user.click(await acceptButton())
    expect(await screen.findByText('Server down.')).toBeTruthy()
    refusal = null
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    await waitFor(() => expect(screen.getByText('The board')).toBeTruthy())
  })
})
