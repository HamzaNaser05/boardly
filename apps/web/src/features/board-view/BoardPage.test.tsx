// @vitest-environment jsdom
import { fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import type {
  BoardCard,
  BoardList,
  Member,
  PermissionKey,
} from './board-view-api'
import { BoardPage } from './BoardPage'

startFakeApi()

const BOARD_ID = '11111111-1111-4111-8111-111111111111'
const BOARD_URL = `/api/v1/boards/${BOARD_ID}`
const NOW = '2026-12-20T09:00:00Z'

function list(id: string, title: string): BoardList {
  return { id, board_id: BOARD_ID, title, created_at: NOW, updated_at: NOW }
}

function card(
  listId: string,
  title: string,
  changes: Partial<BoardCard> = {},
): BoardCard {
  return {
    id: crypto.randomUUID(),
    list_id: listId,
    board_id: BOARD_ID,
    title,
    description: null,
    due_date: null,
    version: 1,
    assignees: [],
    created_at: NOW,
    updated_at: NOW,
    ...changes,
  }
}

function member(name: string): Member {
  return { id: crypto.randomUUID(), display_name: name, role: 'editor' }
}

function fakeBoardApi({
  lists = [],
  cards = [],
  members = [member('Hamza Naser')],
  // A Viewer: the list actions have their own tests (list-actions.test.tsx).
  permissions = ['board.view'],
}: {
  lists?: BoardList[]
  cards?: BoardCard[]
  members?: Member[]
  permissions?: PermissionKey[]
} = {}) {
  server.use(
    http.get('/api/v1/users/me/settings', () =>
      HttpResponse.json({
        theme: 'system',
        time_zone: 'UTC',
        date_format: 'MM/DD/YYYY',
        dashboard_sort: 'last_activity',
      }),
    ),
    http.get(BOARD_URL, () =>
      HttpResponse.json({
        id: BOARD_ID,
        owner_id: crypto.randomUUID(),
        title: 'Roadmap',
        description: 'Plans for the year',
        permissions,
        created_at: NOW,
        updated_at: NOW,
      }),
    ),
    http.get(`${BOARD_URL}/lists`, () => HttpResponse.json(lists)),
    http.get(`${BOARD_URL}/cards`, () => HttpResponse.json(cards)),
    http.get(`${BOARD_URL}/members`, () => HttpResponse.json(members)),
  )
}

// Every call about this board gets the same refusal, like the real API.
function refuseEverything(status: number, code: string) {
  const refuse = () =>
    HttpResponse.json(
      { error: { code, message: 'No.', details: null, request_id: 'r1' } },
      { status },
    )
  server.use(
    http.get('/api/v1/boards/:id', refuse),
    http.get('/api/v1/boards/:id/:part', refuse),
  )
}

function renderBoard(boardId = BOARD_ID) {
  return renderWithQuery(
    <MemoryRouter initialEntries={[`/boards/${boardId}`]}>
      <Routes>
        <Route path="/boards" element={<p>Dashboard</p>} />
        <Route path="/boards/:boardId" element={<BoardPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
})

describe('BoardPage', () => {
  it('shows placeholders until every part has arrived', async () => {
    fakeBoardApi()
    server.use(
      http.get(`${BOARD_URL}/cards`, async () => {
        await delay('infinite')
      }),
    )
    renderBoard()

    expect((await screen.findByRole('status')).textContent).toBe('Loading...')
    expect(screen.queryByText('Roadmap')).toBeNull()
  })

  it('shows the lists in order, each with its own cards in order', async () => {
    fakeBoardApi({
      lists: [list('todo', 'To do'), list('done', 'Done')],
      cards: [
        card('done', 'Plan'),
        card('todo', 'Write'),
        card('todo', 'Test'),
      ],
    })
    renderBoard()

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Roadmap' }),
    ).toBeTruthy()
    expect(screen.getByText('Plans for the year')).toBeTruthy()
    const columns = within(screen.getByRole('main')).getAllByRole('region')
    const cardTitles = columns.map((column) => [
      within(column).getByRole('heading', { level: 2 }).textContent,
      ...within(column)
        .getAllByRole('heading', { level: 3 })
        .map((heading) => heading.textContent),
    ])
    expect(cardTitles).toEqual([
      ['To do', 'Write', 'Test'],
      ['Done', 'Plan'],
    ])
  })

  // jsdom has no layout, so a drop cannot be tested here. But a drag can start: then a copy of
  // the card follows the pointer, so its title is on the page twice.
  it.each([
    ['cannot be dragged by a Viewer', ['board.view'], 1],
    ['can be dragged with card.update', ['board.view', 'card.update'], 2],
  ] satisfies [string, PermissionKey[], number][])(
    'a card %s',
    async (_, permissions, copies) => {
      fakeBoardApi({
        lists: [list('todo', 'To do')],
        cards: [card('todo', 'Write')],
        permissions,
      })
      renderBoard()

      const link = await screen.findByRole('link', { name: 'Write' })
      fireEvent.mouseDown(link, { button: 0, clientX: 0, clientY: 0 })
      fireEvent.mouseMove(document, { clientX: 0, clientY: 20 })

      expect(await screen.findAllByText('Write')).toHaveLength(copies)
      fireEvent.mouseUp(document)
    },
  )

  // The same check for a list. It is dragged by its title.
  it.each([
    ['cannot be dragged by a Viewer', ['board.view'], 1],
    ['can be dragged with list.update', ['board.view', 'list.update'], 2],
  ] satisfies [string, PermissionKey[], number][])(
    'a list %s',
    async (_, permissions, copies) => {
      fakeBoardApi({ lists: [list('todo', 'To do')], permissions })
      renderBoard()

      const title = await screen.findByRole('heading', { name: 'To do' })
      fireEvent.mouseDown(title, { button: 0, clientX: 0, clientY: 0 })
      fireEvent.mouseMove(document, { clientX: 20, clientY: 0 })

      expect(await screen.findAllByText('To do')).toHaveLength(copies)
      fireEvent.mouseUp(document)
    },
  )

  it('shows the due date in my format, and marks an overdue card', async () => {
    fakeBoardApi({
      lists: [list('todo', 'To do')],
      cards: [
        card('todo', 'Late', { due_date: '2020-01-31' }),
        card('todo', 'Later', { due_date: '2999-01-31' }),
      ],
    })
    renderBoard()

    expect(await screen.findByText('Overdue 01/31/2020')).toBeTruthy()
    expect(screen.getByText('Due 01/31/2999')).toBeTruthy()
  })

  it('shows who is assigned to a card', async () => {
    fakeBoardApi({
      lists: [list('todo', 'To do')],
      cards: [
        card('todo', 'Write', {
          assignees: [{ id: 'sara', display_name: 'Sara Ali' }],
        }),
      ],
    })
    renderBoard()

    const assigned = await screen.findByRole('list', { name: 'Assigned to' })
    expect(within(assigned).getByRole('img', { name: 'Sara Ali' })).toBeTruthy()
  })

  it('shows the first five members and how many more there are', async () => {
    const names = [
      'Ann A',
      'Ben B',
      'Cat C',
      'Dan D',
      'Eva E',
      'Fay F',
      'Gus G',
    ]
    fakeBoardApi({ members: names.map(member) })
    renderBoard()

    const group = await screen.findByRole('button', { name: 'Members (7)' })
    const labels = within(group)
      .getAllByRole('img')
      .map((avatar) => avatar.getAttribute('aria-label'))
    expect(labels).toEqual([...names.slice(0, 5), '2 more'])
  })

  it('says so when the board or a list is empty', async () => {
    fakeBoardApi()
    const { unmount } = renderBoard()
    expect(await screen.findByText('This board has no lists yet')).toBeTruthy()
    unmount()

    fakeBoardApi({ lists: [list('todo', 'To do')] })
    renderBoard()
    expect(await screen.findByText('No cards yet')).toBeTruthy()
  })

  it.each([
    ['a board I cannot see', BOARD_ID, 404, 'not_found'],
    ['an address that is not an ID', 'abc', 422, 'validation_error'],
  ])('shows "Board not found" for %s', async (_, boardId, status, code) => {
    fakeBoardApi()
    refuseEverything(status, code)
    const user = userEvent.setup()
    renderBoard(boardId)

    expect(await screen.findByText('Board not found')).toBeTruthy()
    expect(document.title).toBe('Board not found | Boardly')
    await user.click(screen.getByRole('link', { name: 'Go to your boards' }))
    expect(screen.getByText('Dashboard')).toBeTruthy()
  })

  it('shows an error when one part fails, and "Try again" loads it', async () => {
    fakeBoardApi({ lists: [list('todo', 'To do')] })
    server.use(
      http.get(`${BOARD_URL}/cards`, () => HttpResponse.error(), {
        once: true,
      }),
    )
    const user = userEvent.setup()
    renderBoard()

    expect(
      await screen.findByText('Cannot reach the server', { exact: false }),
    ).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByRole('heading', { name: 'To do' })).toBeTruthy()
  })
})
