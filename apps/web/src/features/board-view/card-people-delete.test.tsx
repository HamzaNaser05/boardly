// @vitest-environment jsdom
// Assigning board members to a card (FR-CRD-06) and deleting a card (FR-CRD-07), in the card
// window.
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import type { BoardCard, Member, PermissionKey } from './board-view-api'
import { BoardPage } from './BoardPage'
import { CardWindow } from './CardWindow'

startFakeApi()

const BOARD_ID = '11111111-1111-4111-8111-111111111111'
const BOARD_PATH = `/boards/${BOARD_ID}`
const BOARD_URL = `/api/v1${BOARD_PATH}`
const CARD_PATH = `${BOARD_PATH}/cards/write`
const NOW = '2026-12-20T09:00:00Z'

const VIEWER: PermissionKey[] = ['board.view']
const EDITOR: PermissionKey[] = [...VIEWER, 'card.update']
const ADMIN: PermissionKey[] = [...EDITOR, 'card.delete']

const MEMBERS: Member[] = [
  { id: 'hamza', display_name: 'Hamza Naser', role: 'owner' },
  { id: 'sara', display_name: 'Sara Ali', role: 'viewer' },
]

function refusal(message: string) {
  return HttpResponse.json(
    { error: { code: 'forbidden', message, details: null, request_id: 'r1' } },
    { status: 403 },
  )
}

// A board with the card "Write", which can be assigned and deleted like in the real API.
function fakeBoardApi(permissions: PermissionKey[] = ADMIN) {
  let assignedIds: string[] = []
  let isDeleted = false
  const card = (): BoardCard => ({
    id: 'write',
    list_id: 'todo',
    board_id: BOARD_ID,
    title: 'Write',
    description: null,
    due_date: null,
    version: 1,
    assignees: MEMBERS.filter((m) => assignedIds.includes(m.id)).map(
      ({ id, display_name }) => ({ id, display_name }),
    ),
    created_at: NOW,
    updated_at: NOW,
  })

  server.use(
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
        owner_id: 'hamza',
        title: 'Roadmap',
        description: null,
        created_at: NOW,
        updated_at: NOW,
        permissions,
      }),
    ),
    http.get(`${BOARD_URL}/members`, () => HttpResponse.json(MEMBERS)),
    http.get(`${BOARD_URL}/lists`, () =>
      HttpResponse.json([
        {
          id: 'todo',
          board_id: BOARD_ID,
          title: 'To do',
          created_at: NOW,
          updated_at: NOW,
        },
      ]),
    ),
    http.get(`${BOARD_URL}/cards`, () =>
      HttpResponse.json(isDeleted ? [] : [card()]),
    ),
    http.put(`${BOARD_URL}/cards/write/assignees/:userId`, ({ params }) => {
      assignedIds = [...assignedIds, String(params.userId)]
      return HttpResponse.json(card())
    }),
    http.delete(`${BOARD_URL}/cards/write/assignees/:userId`, ({ params }) => {
      assignedIds = assignedIds.filter((id) => id !== params.userId)
      return new HttpResponse(null, { status: 204 })
    }),
    http.delete(`${BOARD_URL}/cards/write`, () => {
      isDeleted = true
      return new HttpResponse(null, { status: 204 })
    }),
  )
}

// The pages visited so far, oldest first. The last one is open.
async function renderAt(...history: string[]) {
  const router = createMemoryRouter(
    [
      { path: '/boards', element: <p>Dashboard</p> },
      {
        path: '/boards/:boardId',
        element: <BoardPage />,
        children: [{ path: 'cards/:cardId', element: <CardWindow /> }],
      },
    ],
    { initialEntries: history },
  )
  renderWithQuery(<RouterProvider router={router} />)
  await screen.findByRole('heading', { name: 'Roadmap', hidden: true })
  return { router, user: userEvent.setup() }
}

const cardWindow = () => within(screen.getByRole('dialog', { name: 'Write' }))

function person(name: string) {
  return screen.getByRole('menuitemcheckbox', { name })
}

async function openDeleteDialog(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: 'Card actions' }))
  await user.click(await screen.findByRole('menuitem', { name: 'Delete card' }))
  return within(await screen.findByRole('dialog', { name: 'Delete card?' }))
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
})

describe('which actions are shown', () => {
  it.each([
    ['a Viewer', VIEWER, false, false],
    ['an Editor', EDITOR, true, false],
    ['an Admin', ADMIN, true, true],
  ])('to %s', async (_, permissions, canAssign, canDelete) => {
    fakeBoardApi(permissions)
    await renderAt(CARD_PATH)

    const isShown = (name: string) =>
      cardWindow().queryByRole('button', { name }) !== null
    expect(isShown('Assign people')).toBe(canAssign)
    expect(isShown('Card actions')).toBe(canDelete)
  })
})

describe('assigning people', () => {
  it('assigns several members, then removes one', async () => {
    fakeBoardApi(EDITOR)
    const { user } = await renderAt(CARD_PATH)
    expect(cardWindow().getByText('Nobody')).toBeTruthy()

    await user.click(screen.getByRole('button', { name: 'Assign people' }))
    await user.click(person('Sara Ali'))
    // The menu stays open for the next person.
    await waitFor(() =>
      expect(person('Sara Ali').getAttribute('aria-checked')).toBe('true'),
    )
    await user.click(person('Hamza Naser'))
    await waitFor(() =>
      expect(person('Hamza Naser').getAttribute('aria-checked')).toBe('true'),
    )
    await user.click(person('Sara Ali'))
    await waitFor(() =>
      expect(person('Sara Ali').getAttribute('aria-checked')).toBe('false'),
    )

    // Escape closes only the menu.
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('menu')).toBeNull())
    expect(cardWindow().getByText('Hamza Naser')).toBeTruthy()
    expect(cardWindow().queryByText('Sara Ali')).toBeNull()
    expect(await screen.findByText('Assigned to Hamza Naser.')).toBeTruthy()
    expect(
      await screen.findByText('No longer assigned to Sara Ali.'),
    ).toBeTruthy()
  })

  it('shows an error from the API', async () => {
    fakeBoardApi(EDITOR)
    server.use(
      http.put(`${BOARD_URL}/cards/write/assignees/:userId`, () =>
        refusal('You do not have permission to do this.'),
      ),
    )
    const { user } = await renderAt(CARD_PATH)

    await user.click(screen.getByRole('button', { name: 'Assign people' }))
    await user.click(person('Sara Ali'))
    await user.keyboard('{Escape}')

    expect(
      await screen.findByText('You do not have permission to do this.'),
    ).toBeTruthy()
    expect(cardWindow().getByText('Nobody')).toBeTruthy()
  })
})

describe('deleting a card', () => {
  it('asks first, then closes the window and removes the card', async () => {
    fakeBoardApi()
    const { router, user } = await renderAt('/boards', BOARD_PATH)
    await user.click(screen.getByRole('link', { name: 'Write' }))
    await screen.findByRole('dialog', { name: 'Write' })

    const dialog = await openDeleteDialog(user)
    expect(dialog.getByText(/"Write" will be deleted/)).toBeTruthy()
    await user.click(dialog.getByRole('button', { name: 'Delete card' }))

    expect(await screen.findByText('Card deleted.')).toBeTruthy()
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    // Still on the board, not one page further back.
    expect(router.state.location.pathname).toBe(BOARD_PATH)
    expect(await screen.findByText('No cards yet')).toBeTruthy()
  })

  it('does not leave the board if I close the window while waiting', async () => {
    fakeBoardApi()
    let answer = () => {}
    const waiting = new Promise<void>((resolve) => {
      answer = resolve
    })
    server.use(
      http.delete(`${BOARD_URL}/cards/write`, async () => {
        await waiting
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { router, user } = await renderAt('/boards', BOARD_PATH)
    await user.click(screen.getByRole('link', { name: 'Write' }))
    await screen.findByRole('dialog', { name: 'Write' })

    const dialog = await openDeleteDialog(user)
    await user.click(dialog.getByRole('button', { name: 'Delete card' }))
    await user.keyboard('{Escape}')
    await screen.findByRole('dialog', { name: 'Write' })
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    answer()

    expect(await screen.findByText('Card deleted.')).toBeTruthy()
    expect(router.state.location.pathname).toBe(BOARD_PATH)
  })

  it('deletes nothing when the user cancels', async () => {
    fakeBoardApi()
    const { user } = await renderAt(CARD_PATH)

    const dialog = await openDeleteDialog(user)
    await user.click(dialog.getByRole('button', { name: 'Cancel' }))

    // The card window is still open, and the focus is back on the menu button.
    expect(await screen.findByRole('dialog', { name: 'Write' })).toBeTruthy()
    await waitFor(() =>
      expect(document.activeElement).toBe(
        screen.getByRole('button', { name: 'Card actions' }),
      ),
    )
  })

  it('shows an error from the API in the dialog', async () => {
    fakeBoardApi()
    server.use(
      http.delete(`${BOARD_URL}/cards/write`, () =>
        refusal('You do not have permission to do this.'),
      ),
    )
    const { user } = await renderAt(CARD_PATH)

    const dialog = await openDeleteDialog(user)
    await user.click(dialog.getByRole('button', { name: 'Delete card' }))

    expect(
      await dialog.findByText('You do not have permission to do this.'),
    ).toBeTruthy()
  })
})
