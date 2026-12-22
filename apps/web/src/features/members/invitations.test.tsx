// @vitest-environment jsdom
// Inviting people from the Share window (FR-COL-01, FR-COL-02, FR-COL-04, FR-COL-06, FR-COL-07).
import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import type {
  Member,
  PermissionKey,
} from '@/features/board-view/board-view-api'
import { BoardPage } from '@/features/board-view/BoardPage'
import { startSession } from '@/lib/session-store'
import { FakeWebSocket } from '@/test/fake-websocket'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import type { Invitation } from './members-api'

startFakeApi()

const BOARD_ID = '11111111-1111-4111-8111-111111111111'
const BOARD_URL = `/api/v1/boards/${BOARD_ID}`
const NOW = '2026-12-20T09:00:00Z'

const VIEW: PermissionKey[] = ['board.view']
const MANAGE: PermissionKey[] = [...VIEW, 'member.manage']
const MANAGE_ALL: PermissionKey[] = [...MANAGE, 'member.manage_admins']

function invitation(
  name: string,
  role: Invitation['role'],
  isExpired = false,
): Invitation {
  return {
    id: name,
    email: `${name}@example.com`,
    role,
    invited_by_name: 'Ola Owner',
    sent_at: NOW,
    // Late in the evening in UTC: in Amman it is already the 28th.
    expires_at: '2026-12-27T22:30:00Z',
    is_expired: isExpired,
  }
}
const ADAM = invitation('adam', 'admin')
const ERIC = invitation('eric', 'editor')
const OLD = invitation('old', 'viewer', true)

// What the "API" has now, and what it was asked to do.
let saved: { members: Member[]; invitations: Invitation[] }
let calls: string[]
// When set, the API refuses every change with this message.
let refusal: string | null

function refuse(message: string) {
  const error = { code: 'conflict', message, details: null, request_id: 'r1' }
  return HttpResponse.json({ error }, { status: 409 })
}

function fakeApi(
  permissions: PermissionKey[],
  invitations: Invitation[] = [],
  isVerified = true,
) {
  saved = {
    members: [
      { id: 'ola', display_name: 'Ola Owner', role: 'owner' },
      { id: 'me', display_name: 'Me Myself', role: 'admin' },
    ],
    invitations,
  }
  calls = []
  refusal = null
  server.use(
    http.get('/api/v1/users/me', () =>
      HttpResponse.json({
        id: 'me',
        display_name: 'Me Myself',
        is_verified: isVerified,
      }),
    ),
    http.get('/api/v1/users/me/settings', () =>
      HttpResponse.json({
        theme: 'system',
        time_zone: 'Asia/Amman',
        date_format: 'DD/MM/YYYY',
        dashboard_sort: 'last_activity',
      }),
    ),
    http.get(BOARD_URL, () =>
      HttpResponse.json({
        id: BOARD_ID,
        owner_id: 'ola',
        title: 'Roadmap',
        description: null,
        created_at: NOW,
        updated_at: NOW,
        permissions,
      }),
    ),
    http.get(`${BOARD_URL}/lists`, () => HttpResponse.json([])),
    http.get(`${BOARD_URL}/cards`, () => HttpResponse.json([])),
    http.get(`${BOARD_URL}/members`, () => HttpResponse.json(saved.members)),
    http.get(`${BOARD_URL}/invitations`, () => {
      calls.push('load')
      return HttpResponse.json(saved.invitations)
    }),
    http.post(`${BOARD_URL}/invitations`, async ({ request }) => {
      const body = (await request.json()) as Pick<Invitation, 'email' | 'role'>
      calls.push(`send ${body.email} ${body.role}`)
      if (refusal) return refuse(refusal)
      const sent = { ...invitation('new', body.role), email: body.email }
      // As the real API: an expired invitation for the same person is replaced.
      saved.invitations = [
        sent,
        ...saved.invitations.filter((item) => item.email !== body.email),
      ]
      return HttpResponse.json(sent, { status: 201 })
    }),
    http.delete(`${BOARD_URL}/invitations/:id`, ({ params }) => {
      calls.push(`revoke ${String(params.id)}`)
      if (refusal) return refuse(refusal)
      saved.invitations = saved.invitations.filter(
        (item) => item.id !== params.id,
      )
      return new HttpResponse(null, { status: 204 })
    }),
  )
}

function renderBoard() {
  const router = createMemoryRouter(
    [
      { path: '/boards/:boardId', element: <BoardPage /> },
      { path: '/settings', element: <p>Settings page</p> },
    ],
    { initialEntries: [`/boards/${BOARD_ID}`] },
  )
  renderWithQuery(<RouterProvider router={router} />)
}

async function openWindow() {
  const user = userEvent.setup()
  renderBoard()
  await user.click(await screen.findByRole('button', { name: 'Share' }))
  await screen.findByRole('dialog', { name: 'Share board' })
  return user
}

const pendingList = () =>
  screen.findByRole('list', { name: 'Pending invitations' })
const emailField = () =>
  screen.getByLabelText<HTMLInputElement>('Invite by email')
const roleField = () => screen.getByRole('combobox', { name: 'Role' })
const sendButton = () => screen.getByRole('button', { name: 'Send invitation' })

beforeEach(() => {
  resetSession()
  startSession('token-1')
})

describe('who sees what', () => {
  it('has no Share button for a Viewer or an Editor, and does not ask the API', async () => {
    fakeApi(VIEW, [ERIC])
    renderBoard()
    await screen.findByRole('button', { name: /^Members/ })

    expect(screen.queryByRole('button', { name: 'Share' })).toBeNull()
    expect(calls).toEqual([])
  })

  it.each([
    ['an Admin', MANAGE, ['Editor', 'Viewer'], ['eric', 'old']],
    [
      'the Owner',
      MANAGE_ALL,
      ['Admin', 'Editor', 'Viewer'],
      ['adam', 'eric', 'old'],
    ],
  ])(
    'lets %s offer and revoke the right roles',
    async (_, permissions, roles, revocable) => {
      fakeApi(permissions, [ADAM, ERIC, OLD])
      const user = await openWindow()

      const list = await pendingList()
      expect(within(list).getAllByRole('listitem')).toHaveLength(3)
      const buttons = within(list).getAllByRole('button', { name: /^Revoke/ })
      expect(buttons.map((item) => item.getAttribute('aria-label'))).toEqual(
        revocable.map(
          (name) => `Revoke the invitation for ${name}@example.com`,
        ),
      )

      expect(roleField().textContent).toBe('Viewer')
      await user.click(roleField())
      const options = await screen.findAllByRole('option')
      expect(options.map((option) => option.textContent)).toEqual(roles)
    },
  )

  it('sends an unverified user to Settings, but still lets them revoke', async () => {
    fakeApi(MANAGE_ALL, [OLD], false)
    const user = await openWindow()

    const list = await pendingList()
    expect(within(list).getByRole('button', { name: /^Revoke/ })).toBeTruthy()
    expect(within(list).queryByRole('button', { name: /^Send/ })).toBeNull()
    expect(screen.queryByLabelText('Invite by email')).toBeNull()
    await user.click(screen.getByRole('link', { name: 'Verify account' }))
    expect(await screen.findByText('Settings page')).toBeTruthy()
  })
})

describe('sending an invitation', () => {
  it('sends it, says so, shows it and empties the form', async () => {
    fakeApi(MANAGE)
    const user = await openWindow()
    expect(await screen.findByText('Nobody is waiting.')).toBeTruthy()

    await user.type(emailField(), ' sara@example.com ')
    await user.click(roleField())
    await user.click(await screen.findByRole('option', { name: 'Editor' }))
    await user.click(sendButton())

    expect(
      await screen.findByText('Invitation sent to sara@example.com.'),
    ).toBeTruthy()
    expect(calls).toContain('send sara@example.com editor')
    expect(
      within(await pendingList()).getByText('sara@example.com'),
    ).toBeTruthy()
    await waitFor(() => expect(emailField().value).toBe(''))
    expect(roleField().textContent).toBe('Viewer')
  })

  it('is ready to type an email, and gives the focus back at the end', async () => {
    fakeApi(MANAGE)
    const user = await openWindow()
    expect(document.activeElement).toBe(emailField())

    await user.keyboard('{Escape}')
    await waitFor(() =>
      expect(document.activeElement).toBe(
        screen.getByRole('button', { name: 'Share' }),
      ),
    )
  })

  it('refuses a wrong email without asking the API', async () => {
    fakeApi(MANAGE)
    const user = await openWindow()

    await user.type(emailField(), 'sara{Enter}')

    expect(await screen.findByText('Enter a valid email address.')).toBeTruthy()
    expect(calls.filter((call) => call.startsWith('send'))).toEqual([])
  })

  it('shows the reason and keeps the email when the API refuses', async () => {
    fakeApi(MANAGE)
    refusal = 'This person is already a member of this board.'
    const user = await openWindow()

    await user.type(emailField(), 'sara@example.com{Enter}')

    expect(await screen.findByText(refusal)).toBeTruthy()
    expect(emailField().value).toBe('sara@example.com')
  })
})

describe('pending invitations', () => {
  it('shows who sent each one, and the expiry day where the user is', async () => {
    fakeApi(MANAGE, [ERIC, OLD])
    await openWindow()

    const [eric, old] = within(await pendingList()).getAllByRole('listitem')
    expect(eric.textContent).toContain(
      'Invited by Ola Owner. Expires on 28/12/2026.',
    )
    expect(within(eric).queryByText('Expired')).toBeNull()
    expect(old.textContent).toContain('Expired on 28/12/2026.')
    expect(within(old).getByText('Expired')).toBeTruthy()
  })

  it('revokes at once and says so', async () => {
    fakeApi(MANAGE, [ERIC])
    const user = await openWindow()

    await user.click(await screen.findByRole('button', { name: /^Revoke/ }))

    expect(
      await screen.findByText('Invitation for eric@example.com revoked.'),
    ).toBeTruthy()
    expect(calls).toContain('revoke eric')
    expect(await screen.findByText('Nobody is waiting.')).toBeTruthy()
  })

  it('says why and loads the list again when revoking is refused', async () => {
    fakeApi(MANAGE, [ERIC])
    const user = await openWindow()
    const revoke = await screen.findByRole('button', { name: /^Revoke/ })
    // Somebody else was faster.
    refusal = 'Invitation not found.'
    saved.invitations = []

    await user.click(revoke)

    expect(await screen.findByText('Nobody is waiting.')).toBeTruthy()
    expect(screen.getByText('Invitation not found.')).toBeTruthy()
  })

  it('sends an expired one again, with the same role', async () => {
    fakeApi(MANAGE, [ERIC, OLD])
    const user = await openWindow()

    // Only the expired one has this button.
    await user.click(await screen.findByRole('button', { name: /^Send again/ }))

    expect(
      await screen.findByText('Invitation sent to old@example.com.'),
    ).toBeTruthy()
    expect(calls).toContain('send old@example.com viewer')
    expect(screen.queryByText('Expired')).toBeNull()
  })

  it('offers to try again when the list cannot be loaded', async () => {
    fakeApi(MANAGE, [ERIC])
    server.use(
      http.get(`${BOARD_URL}/invitations`, () => refuse('Not now.'), {
        once: true,
      }),
    )
    const user = await openWindow()

    expect(await screen.findByText('Not now.')).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(
      within(await pendingList()).getByText('eric@example.com'),
    ).toBeTruthy()
  })

  it('removes an invitation, live, when the person accepts', async () => {
    fakeApi(MANAGE, [ERIC])
    await openWindow()
    await pendingList()

    saved.invitations = []
    saved.members = [
      ...saved.members,
      { id: 'eric', display_name: 'Eric New', role: 'editor' },
    ]
    act(() =>
      FakeWebSocket.last().message({
        event: 'member.added',
        board_id: BOARD_ID,
        payload: { user_id: 'eric', role: 'editor' },
      }),
    )

    expect(await screen.findByText('Nobody is waiting.')).toBeTruthy()
    // They are a member now: one more circle behind the window.
    expect(
      screen.getByRole('button', { name: 'Members (3)', hidden: true }),
    ).toBeTruthy()
  })
})
