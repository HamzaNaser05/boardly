// @vitest-environment jsdom
// Moving a card in its window, without dragging (FR-RT-10).
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import type { BoardCard, PermissionKey } from './board-view-api'
import { BoardPage } from './BoardPage'
import { CardWindow } from './CardWindow'
import { moveCard } from './move-card'

startFakeApi()

const BOARD_ID = '11111111-1111-4111-8111-111111111111'
const BOARD_PATH = `/boards/${BOARD_ID}`
const BOARD_URL = `/api/v1${BOARD_PATH}`
const NOW = '2026-12-20T09:00:00Z'

const VIEWER: PermissionKey[] = ['board.view']
const EDITOR: PermissionKey[] = [...VIEWER, 'card.update']

function list(id: string, title: string) {
  return { id, board_id: BOARD_ID, title, created_at: NOW, updated_at: NOW }
}

// The ID of a card is also its title, so the tests are easy to read.
function card(id: string, listId: string): BoardCard {
  return {
    id,
    list_id: listId,
    board_id: BOARD_ID,
    title: id,
    description: null,
    due_date: null,
    version: 1,
    assignees: [],
    created_at: NOW,
    updated_at: NOW,
  }
}

type MoveBody = {
  version: number
  list_id: string
  after_card_id: string | null
}

// To do: A, B, C. Done: X, Y. Later: no cards.
// The API answers a move only when the test calls `answer`.
function fakeBoardApi({
  permissions = EDITOR,
  refuse = false,
}: { permissions?: PermissionKey[]; refuse?: boolean } = {}) {
  let cards = [
    card('A', 'todo'),
    card('B', 'todo'),
    card('C', 'todo'),
    card('X', 'done'),
    card('Y', 'done'),
  ]
  const sent: MoveBody[] = []
  let answer = () => {}
  const answered = new Promise<void>((resolve) => {
    answer = resolve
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
        owner_id: 'owner',
        title: 'Roadmap',
        description: null,
        created_at: NOW,
        updated_at: NOW,
        permissions,
      }),
    ),
    http.get(`${BOARD_URL}/members`, () => HttpResponse.json([])),
    http.get(`${BOARD_URL}/lists`, () =>
      HttpResponse.json([
        list('todo', 'To do'),
        list('done', 'Done'),
        list('later', 'Later'),
      ]),
    ),
    http.get(`${BOARD_URL}/cards`, () => HttpResponse.json(cards)),
    http.post(`${BOARD_URL}/cards/:id/move`, async ({ request, params }) => {
      const body = (await request.json()) as MoveBody
      sent.push(body)
      await answered
      if (refuse) {
        return HttpResponse.json(
          {
            error: {
              code: 'forbidden',
              message: 'No.',
              details: null,
              request_id: 'r1',
            },
          },
          { status: 403 },
        )
      }
      const cardId = String(params.id)
      cards = moveCard(cards, {
        cardId,
        listId: body.list_id,
        afterCardId: body.after_card_id,
      }).map((item) => (item.id === cardId ? { ...item, version: 2 } : item))
      return HttpResponse.json(cards.find((item) => item.id === cardId))
    }),
  )
  return { sent, answer }
}

// Opens the window of card B, the second card of "To do".
async function openCard() {
  const user = userEvent.setup()
  const router = createMemoryRouter(
    [
      {
        path: '/boards/:boardId',
        element: <BoardPage />,
        children: [{ path: 'cards/:cardId', element: <CardWindow /> }],
      },
    ],
    { initialEntries: [`${BOARD_PATH}/cards/B`] },
  )
  renderWithQuery(<RouterProvider router={router} />)
  const dialog = within(await screen.findByRole('dialog'))
  return { user, dialog }
}

type OpenCard = Awaited<ReturnType<typeof openCard>>

const pressMove = ({ user, dialog }: OpenCard) =>
  user.click(dialog.getByRole('button', { name: 'Move' }))

const shownIn = ({ dialog }: OpenCard, label: string) =>
  dialog.getByRole('combobox', { name: label }).textContent

// Opens a dropdown and gives the texts of its choices.
async function openDropdown({ user, dialog }: OpenCard, label: string) {
  await user.click(dialog.getByRole('combobox', { name: label }))
  const options = await screen.findAllByRole('option')
  return options.map((option) => option.textContent)
}

async function choose(open: OpenCard, label: string, choice: string) {
  await openDropdown(open, label)
  await open.user.click(screen.getByRole('option', { name: choice }))
}

// The titles of the cards in one list of the board, behind the window.
function cardsIn(listTitle: string) {
  // The window hides the board from screen readers, so we ask for hidden parts too.
  const column = screen.getByRole('region', { name: listTitle, hidden: true })
  return within(column)
    .queryAllByRole('article', { hidden: true })
    .map((item) => within(item).getByRole('heading', { hidden: true }))
    .map((heading) => heading.textContent)
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
})

it('does not offer a Viewer to move the card', async () => {
  fakeBoardApi({ permissions: VIEWER })
  const { dialog } = await openCard()

  expect(dialog.getByRole('heading', { name: 'List' })).toBeTruthy()
  expect(dialog.queryByRole('button', { name: 'Move' })).toBeNull()
})

describe('choosing a place', () => {
  it('starts with the place where the card is', async () => {
    fakeBoardApi()
    const open = await openCard()
    await pressMove(open)

    expect(shownIn(open, 'Move to list')).toBe('To do')
    expect(document.activeElement).toBe(
      open.dialog.getByRole('combobox', { name: 'Move to list' }),
    )
    expect(shownIn(open, 'Position')).toBe('2 (current)')
    expect(await openDropdown(open, 'Position')).toEqual([
      '1',
      '2 (current)',
      '3',
    ])
  })

  it('suggests the last place of another list', async () => {
    fakeBoardApi()
    const open = await openCard()
    await pressMove(open)

    await choose(open, 'Move to list', 'Done')
    expect(shownIn(open, 'Position')).toBe('3')
    await choose(open, 'Move to list', 'Later')
    expect(shownIn(open, 'Position')).toBe('1')
  })
})

describe('moving the card', () => {
  it('shows it at once on the board, and allows edits again when saved', async () => {
    const api = fakeBoardApi()
    const open = await openCard()
    await pressMove(open)
    await choose(open, 'Move to list', 'Done')
    await choose(open, 'Position', '2')
    await pressMove(open)

    // The API has not answered yet.
    expect(cardsIn('To do')).toEqual(['A', 'C'])
    expect(cardsIn('Done')).toEqual(['X', 'B', 'Y'])
    expect(open.dialog.getByText('In list:').textContent).toBe('In list: Done')
    await waitFor(() =>
      expect(api.sent).toEqual([
        { version: 1, list_id: 'done', after_card_id: 'X' },
      ]),
    )
    // An edit now would start with the old version, and be refused later.
    const edit = { name: 'Edit title and description' }
    expect(open.dialog.queryByRole('button', edit)).toBeNull()

    api.answer()
    expect(await open.dialog.findByRole('button', edit)).toBeTruthy()
    expect(cardsIn('Done')).toEqual(['X', 'B', 'Y'])
    expect(await screen.findByText('Card moved.')).toBeTruthy()
    // The keyboard focus is back on the button that opened the form.
    expect(document.activeElement).toBe(
      open.dialog.getByRole('button', { name: 'Move' }),
    )
  })

  it('puts it back and says why when the API refuses', async () => {
    const api = fakeBoardApi({ refuse: true })
    const open = await openCard()
    await pressMove(open)
    await choose(open, 'Position', '1')
    await pressMove(open)
    expect(cardsIn('To do')).toEqual(['B', 'A', 'C'])

    api.answer()

    expect(
      await screen.findByText('We could not move the card. No.'),
    ).toBeTruthy()
    expect(cardsIn('To do')).toEqual(['A', 'B', 'C'])
    expect(screen.queryByText('Card moved.')).toBeNull()

    // The toast can be closed, and the window stays open.
    await open.user.click(screen.getByRole('button', { name: 'Close toast' }))
    await waitFor(() =>
      expect(screen.queryByText('We could not move the card. No.')).toBeNull(),
    )
    expect(screen.getByRole('dialog')).toBeTruthy()
  })

  it('sends nothing when the place did not change', async () => {
    const api = fakeBoardApi()
    const open = await openCard()
    await pressMove(open)
    await pressMove(open)

    expect(open.dialog.queryByLabelText('Position')).toBeNull()
    expect(api.sent).toEqual([])
  })

  it('closes only the form with Escape, and moves nothing', async () => {
    const api = fakeBoardApi()
    const open = await openCard()
    await pressMove(open)
    await choose(open, 'Move to list', 'Done')
    await open.user.keyboard('{Escape}')

    expect(open.dialog.queryByLabelText('Position')).toBeNull()
    expect(open.dialog.getByRole('button', { name: 'Move' })).toBeTruthy()
    expect(api.sent).toEqual([])
  })
})
