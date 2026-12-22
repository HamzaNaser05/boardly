// @vitest-environment jsdom
// The members window: roles, removing and leaving (FR-COL-08 to FR-COL-10, FR-BRD-06).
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

startFakeApi()

const BOARD_ID = '11111111-1111-4111-8111-111111111111'
const BOARD_URL = `/api/v1/boards/${BOARD_ID}`
const NOW = '2026-12-20T09:00:00Z'
const CLOSED_NO_ACCESS = 4404

const VIEW: PermissionKey[] = ['board.view']
const MANAGE: PermissionKey[] = [...VIEW, 'member.manage']
const MANAGE_ALL: PermissionKey[] = [...MANAGE, 'member.manage_admins']

const OLA: Member = { id: 'ola', display_name: 'Ola Owner', role: 'owner' }
const ADA: Member = { id: 'ada', display_name: 'Ada Admin', role: 'admin' }
const ALI: Member = { id: 'ali', display_name: 'Ali Admin', role: 'admin' }
const EVA: Member = { id: 'eva', display_name: 'Eva Editor', role: 'editor' }
const VIC: Member = { id: 'vic', display_name: 'Vic Viewer', role: 'viewer' }
const EVERYONE = [OLA, ADA, ALI, EVA, VIC]

// What the "API" has now, and the changes it was asked for.
let saved: { members: Member[]; permissions: PermissionKey[] }
let changes: string[]
// When set, the API refuses every change with this message.
let refusal: string | null

function answerChange(change: string, apply: () => void) {
  changes.push(change)
  if (refusal) {
    const error = { code: 'conflict', message: refusal, details: null }
    return HttpResponse.json(
      { error: { ...error, request_id: 'r1' } },
      { status: 409 },
    )
  }
  apply()
  return new HttpResponse(null, { status: 204 })
}

function fakeApi(
  userId: string,
  permissions: PermissionKey[],
  members = EVERYONE,
) {
  saved = { members, permissions }
  changes = []
  refusal = null
  const remove = (id: unknown) => {
    saved.members = saved.members.filter((member) => member.id !== id)
  }
  server.use(
    http.get('/api/v1/users/me', () =>
      HttpResponse.json({ id: userId, display_name: 'Me', is_verified: true }),
    ),
    http.get('/api/v1/users/me/settings', () =>
      HttpResponse.json({
        theme: 'system',
        time_zone: 'UTC',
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
        permissions: saved.permissions,
      }),
    ),
    http.get(`${BOARD_URL}/lists`, () => HttpResponse.json([])),
    http.get(`${BOARD_URL}/cards`, () => HttpResponse.json([])),
    http.get(`${BOARD_URL}/members`, () => HttpResponse.json(saved.members)),
    http.patch(`${BOARD_URL}/members/:id`, async ({ request, params }) => {
      const { role } = (await request.json()) as { role: Member['role'] }
      return answerChange(`${String(params.id)} -> ${role}`, () => {
        saved.members = saved.members.map((member) =>
          member.id === params.id ? { ...member, role } : member,
        )
      })
    }),
    http.delete(`${BOARD_URL}/members/:id`, ({ params }) =>
      answerChange(`remove ${String(params.id)}`, () => remove(params.id)),
    ),
  )
}

async function openWindow() {
  const user = userEvent.setup()
  const router = createMemoryRouter(
    [
      { path: '/boards', element: <p>Dashboard</p> },
      { path: '/boards/:boardId', element: <BoardPage /> },
    ],
    { initialEntries: [`/boards/${BOARD_ID}`] },
  )
  renderWithQuery(<RouterProvider router={router} />)
  await user.click(await screen.findByRole('button', { name: /^Members/ }))
  const dialog = await screen.findByRole('dialog', { name: 'Members' })
  await within(dialog).findAllByRole('listitem')
  return { user, dialog }
}

type User = ReturnType<typeof userEvent.setup>

async function chooseRole(user: User, name: string, role: string) {
  await user.click(screen.getByRole('combobox', { name: `Role of ${name}` }))
  await user.click(await screen.findByRole('option', { name: role }))
}

const row = (name: string) =>
  screen.getByText(name).closest<HTMLElement>('li') as HTMLElement

beforeEach(() => {
  resetSession()
  startSession('token-1')
})

describe('what each user can do', () => {
  it.each([
    ['a Viewer', 'vic', VIEW, [], true],
    ['an Editor', 'eva', VIEW, [], true],
    ['an Admin', 'ada', MANAGE, ['Eva Editor', 'Vic Viewer'], true],
    [
      'the Owner',
      'ola',
      MANAGE_ALL,
      ['Ada Admin', 'Ali Admin', 'Eva Editor', 'Vic Viewer'],
      false,
    ],
    [
      'a Super Admin who is not a member',
      'root',
      MANAGE_ALL,
      ['Ola Owner', 'Ada Admin', 'Ali Admin', 'Eva Editor', 'Vic Viewer'],
      false,
    ],
  ])(
    'shows %s the right buttons',
    async (_, userId, permissions, manageable, canLeave) => {
      fakeApi(userId, permissions)
      const { dialog } = await openWindow()

      const names = (role: string, prefix: string) =>
        within(dialog)
          .queryAllByRole(role)
          .map((item) => item.getAttribute('aria-label') ?? '')
          .filter((label) => label.startsWith(prefix))
          .map((label) => label.slice(prefix.length))
      expect(names('combobox', 'Role of ')).toEqual(manageable)
      expect(names('button', 'Remove ')).toEqual(manageable)
      expect(
        within(dialog).queryByRole('button', { name: 'Leave board' }) !== null,
      ).toBe(canLeave)
    },
  )

  it('shows only the members, not the invitations', async () => {
    fakeApi('ola', MANAGE_ALL)
    const { dialog } = await openWindow()

    expect(within(dialog).queryByLabelText('Invite by email')).toBeNull()
    expect(within(dialog).queryByText('Pending invitations')).toBeNull()
  })

  it('marks the user, and shows the role of people they cannot change', async () => {
    fakeApi('ada', MANAGE)
    await openWindow()

    expect(row('Ada Admin').textContent).toContain('(you)')
    expect(row('Ali Admin').textContent).not.toContain('(you)')
    expect(within(row('Ola Owner')).getByText('Owner')).toBeTruthy()
    expect(within(row('Ali Admin')).getByText('Admin')).toBeTruthy()
  })

  it.each([
    ['an Admin', 'ada', MANAGE, ['Editor', 'Viewer']],
    ['the Owner', 'ola', MANAGE_ALL, ['Admin', 'Editor', 'Viewer']],
  ])('lets %s give the right roles', async (_, userId, permissions, roles) => {
    fakeApi(userId, permissions)
    const { user } = await openWindow()

    await user.click(
      screen.getByRole('combobox', { name: 'Role of Vic Viewer' }),
    )
    const options = await screen.findAllByRole('option')
    expect(options.map((option) => option.textContent)).toEqual(roles)
  })
})

describe('changing a role', () => {
  it('saves at once and says so', async () => {
    fakeApi('ola', MANAGE_ALL)
    const { user } = await openWindow()

    await chooseRole(user, 'Vic Viewer', 'Editor')

    expect(await screen.findByText('Vic Viewer is now Editor.')).toBeTruthy()
    expect(changes).toEqual(['vic -> editor'])
    expect(
      screen.getByRole('combobox', { name: 'Role of Vic Viewer' }).textContent,
    ).toBe('Editor')
  })

  it('shows the old role and the reason when the API refuses', async () => {
    fakeApi('ola', MANAGE_ALL)
    refusal = 'Not possible now.'
    const { user } = await openWindow()

    await chooseRole(user, 'Vic Viewer', 'Editor')

    expect(await screen.findByText('Not possible now.')).toBeTruthy()
    expect(
      screen.getByRole('combobox', { name: 'Role of Vic Viewer' }).textContent,
    ).toBe('Viewer')
  })

  it('asks first when a Super Admin changes the Owner', async () => {
    fakeApi('root', MANAGE_ALL)
    const { user } = await openWindow()

    await chooseRole(user, 'Ola Owner', 'Viewer')
    let question = await screen.findByRole('dialog', {
      name: 'Make Ola Owner Viewer?',
    })
    expect(question.textContent).toContain('The board will get a new Owner')
    await user.click(within(question).getByRole('button', { name: 'Cancel' }))
    expect(changes).toEqual([])

    await chooseRole(user, 'Ola Owner', 'Viewer')
    question = await screen.findByRole('dialog', {
      name: 'Make Ola Owner Viewer?',
    })
    await user.click(
      within(question).getByRole('button', { name: 'Change Owner' }),
    )
    expect(await screen.findByText('Ola Owner is now Viewer.')).toBeTruthy()
    expect(changes).toEqual(['ola -> viewer'])
  })

  it('waits for an answer when the role is chosen with the keyboard', async () => {
    fakeApi('root', MANAGE_ALL)
    const { user } = await openWindow()

    screen.getByRole('combobox', { name: 'Role of Ola Owner' }).focus()
    await user.keyboard('{Enter}')
    await screen.findByRole('option', { name: 'Viewer' })
    await user.keyboard('v{Enter}')

    // The same Enter must not press a button of the question.
    expect(
      await screen.findByRole('dialog', { name: 'Make Ola Owner Viewer?' }),
    ).toBeTruthy()
    expect(changes).toEqual([])
  })
})

describe('removing a member', () => {
  it('asks first, then removes them from the list', async () => {
    fakeApi('ada', MANAGE)
    const { user } = await openWindow()

    await user.click(screen.getByRole('button', { name: 'Remove Eva Editor' }))
    const question = await screen.findByRole('dialog', {
      name: 'Remove Eva Editor?',
    })
    expect(question.textContent).not.toContain('new Owner')
    expect(changes).toEqual([])
    await user.click(within(question).getByRole('button', { name: 'Remove' }))

    expect(await screen.findByText('Eva Editor was removed.')).toBeTruthy()
    expect(changes).toEqual(['remove eva'])
    await waitFor(() => expect(screen.queryByText('Eva Editor')).toBeNull())
    // The window is still open.
    expect(screen.getByRole('dialog', { name: 'Members' })).toBeTruthy()
  })

  it('keeps the question open with the reason when the API refuses', async () => {
    fakeApi('ada', MANAGE)
    refusal = 'Not possible now.'
    const { user } = await openWindow()

    await user.click(screen.getByRole('button', { name: 'Remove Eva Editor' }))
    await user.click(await screen.findByRole('button', { name: 'Remove' }))

    expect(await screen.findByText('Not possible now.')).toBeTruthy()
    expect(
      screen.getByRole('dialog', { name: 'Remove Eva Editor?' }),
    ).toBeTruthy()
  })

  it('says that the board gets a new Owner when the Owner is removed', async () => {
    fakeApi('root', MANAGE_ALL)
    const { user } = await openWindow()

    await user.click(screen.getByRole('button', { name: 'Remove Ola Owner' }))
    const question = await screen.findByRole('dialog', {
      name: 'Remove Ola Owner?',
    })
    expect(question.textContent).toContain('The board will get a new Owner')
  })

  it('says that the board is deleted when the Owner is alone, then leaves the page', async () => {
    fakeApi('root', MANAGE_ALL, [OLA])
    const { user } = await openWindow()
    // Nobody could take over, so there is no other role to choose.
    expect(screen.queryByRole('combobox', { name: /^Role of/ })).toBeNull()

    await user.click(screen.getByRole('button', { name: 'Remove Ola Owner' }))
    const question = await screen.findByRole('dialog', {
      name: 'Remove Ola Owner and delete the board?',
    })
    expect(question.textContent).toContain('This cannot be undone')
    await user.click(
      within(question).getByRole('button', { name: 'Remove and delete board' }),
    )

    expect(await screen.findByText('Dashboard')).toBeTruthy()
    expect(await screen.findByText('Board deleted.')).toBeTruthy()
  })
})

describe('leaving the board', () => {
  it('asks first, then goes to the dashboard with one message', async () => {
    fakeApi('eva', VIEW)
    // The API closes the live connection before it answers.
    server.use(
      http.delete(`${BOARD_URL}/members/me`, () =>
        answerChange('leave', () =>
          act(() => FakeWebSocket.last().closeWith(CLOSED_NO_ACCESS)),
        ),
      ),
    )
    const { user } = await openWindow()

    await user.click(screen.getByRole('button', { name: 'Leave board' }))
    const question = await screen.findByRole('dialog', {
      name: 'Leave this board?',
    })
    expect(changes).toEqual([])
    await user.click(
      within(question).getByRole('button', { name: 'Leave board' }),
    )

    expect(await screen.findByText('Dashboard')).toBeTruthy()
    expect(await screen.findByText('You left the board.')).toBeTruthy()
    expect(changes).toEqual(['leave'])
    expect(screen.queryByText('This board is no longer available.')).toBeNull()
  })
})

describe('live changes while the window is open', () => {
  it('shows the buttons of a new role', async () => {
    fakeApi('eva', VIEW)
    const { dialog } = await openWindow()
    expect(within(dialog).queryByRole('combobox')).toBeNull()

    saved.permissions = MANAGE
    saved.members = EVERYONE.map((member) =>
      member.id === 'eva' ? { ...member, role: 'admin' } : member,
    )
    act(() =>
      FakeWebSocket.last().message({
        event: 'member.role_changed',
        board_id: BOARD_ID,
        payload: { user_id: 'eva', role: 'admin' },
      }),
    )

    expect(
      await within(dialog).findByRole('combobox', {
        name: 'Role of Vic Viewer',
      }),
    ).toBeTruthy()
    expect(within(row('Eva Editor')).getByText('Admin')).toBeTruthy()
  })
})
