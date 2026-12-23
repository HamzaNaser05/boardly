// @vitest-environment jsdom
// The board page while others change the board.
import { act, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import type { BoardCard } from '@/features/board-view/board-view-api'
import { BoardPage } from '@/features/board-view/BoardPage'
import { CardWindow } from '@/features/board-view/CardWindow'
import { startSession } from '@/lib/session-store'
import { FakeWebSocket } from '@/test/fake-websocket'
import { answerBoardView } from '@/test/board-view'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import type { BoardEvent } from './live-connection'

startFakeApi()

const BOARD_ID = '11111111-1111-4111-8111-111111111111'
const BOARD_URL = `/api/v1/boards/${BOARD_ID}`
const NOW = '2026-12-20T09:00:00Z'
const dates = { created_at: NOW, updated_at: NOW }

function card(id: string, title: string, version = 1): BoardCard {
  return {
    ...dates,
    id,
    board_id: BOARD_ID,
    list_id: 'l1',
    title,
    description: null,
    due_date: null,
    version,
    assignees: [],
  }
}

// What the "API" has now. A test changes it, like another user would.
let saved: {
  title: string
  lists: string[]
  cards: BoardCard[]
  permissions: string[]
}
// What was asked for, in order: the board, or the comments of the open card.
let calls: string[]

beforeEach(() => {
  resetSession()
  startSession('token-1')
  saved = {
    title: 'Roadmap',
    lists: ['To do'],
    cards: [card('c1', 'First')],
    permissions: ['board.view', 'board.delete', 'card.update'],
  }
  calls = []
  server.use(
    http.get('/api/v1/users/me/settings', () =>
      HttpResponse.json({
        theme: 'system',
        time_zone: 'UTC',
        date_format: 'MM/DD/YYYY',
        dashboard_sort: 'last_activity',
      }),
    ),
    http.get(`${BOARD_URL}/cards/c1/comments`, () => {
      calls.push('comments')
      return HttpResponse.json({ comments: [], has_more: false })
    }),
    answerBoardView(BOARD_URL, () => {
      calls.push('board')
      return {
        board: {
          ...dates,
          id: BOARD_ID,
          owner_id: 'u1',
          title: saved.title,
          description: null,
          permissions: saved.permissions,
        },
        lists: saved.lists.map((title, index) => ({
          ...dates,
          id: `l${index + 1}`,
          board_id: BOARD_ID,
          title,
        })),
        cards: saved.cards,
        members: [{ id: 'u1', display_name: 'Hamza Naser', role: 'owner' }],
      }
    }),
  )
})

function renderBoard(path = '') {
  const router = createMemoryRouter(
    [
      { path: '/boards', element: <p>Dashboard</p> },
      {
        path: '/boards/:boardId',
        element: <BoardPage />,
        children: [{ path: 'cards/:cardId', element: <CardWindow /> }],
      },
    ],
    { initialEntries: [`/boards/${BOARD_ID}${path}`] },
  )
  return renderWithQuery(<RouterProvider router={router} />)
}

const boardCalls = () => calls.filter((call) => call === 'board').length

async function openLiveBoard(path = '') {
  const page = renderBoard(path)
  await waitFor(() => expect(FakeWebSocket.all).toHaveLength(1))
  act(() => FakeWebSocket.last().message({ type: 'ready' }))
  // Once to open the board, and once when the live connection is ready.
  await waitFor(() => expect(boardCalls()).toBe(2))
  calls = []
  return page
}

function receive(event: BoardEvent['event'], payload = {}) {
  act(() =>
    FakeWebSocket.last().message({ event, board_id: BOARD_ID, payload }),
  )
}

describe('a live board', () => {
  it('does not load the board again for a comment', async () => {
    await openLiveBoard('/cards/c1')

    receive('comment.created', { card_id: 'c1' })
    // Something that does load it, so we know the first event was handled too.
    receive('board.updated')

    await waitFor(() => expect(calls).toHaveLength(2))
    expect([...calls].sort()).toEqual(['board', 'comments'])
  })

  it('loads everything again once it is connected, so nothing is missed', async () => {
    renderBoard()
    await waitFor(() => expect(FakeWebSocket.all).toHaveLength(1))
    expect(screen.queryByText('Live')).toBeNull()
    saved.cards.push(card('c2', 'Added while connecting'))

    act(() => FakeWebSocket.last().message({ type: 'ready' }))

    expect(await screen.findByText('Added while connecting')).toBeDefined()
    expect(screen.getByText('Live')).toBeDefined()
  })

  it.each<[BoardEvent['event'], string[]]>([
    ['card.created', ['board']],
    ['card.updated', ['board']],
    ['card.moved', ['board']],
    ['card.deleted', ['board']],
    ['list.created', ['board']],
    ['list.updated', ['board']],
    ['list.moved', ['board']],
    ['list.deleted', ['board']],
    ['board.updated', ['board']],
    ['comment.created', ['comments']],
    ['comment.updated', ['comments']],
    ['comment.deleted', ['comments']],
    ['member.added', ['board', 'comments']],
    ['member.role_changed', ['board', 'comments']],
    ['member.removed', ['board', 'comments']],
  ])(
    'loads the board once, or only the comments, after %s',
    async (event, expected) => {
      await openLiveBoard('/cards/c1')

      receive(event, { card_id: 'c1' })

      await waitFor(() => expect([...calls].sort()).toEqual(expected))
    },
  )

  it('keeps showing the board when loading it again fails', async () => {
    await openLiveBoard()
    server.use(
      http.get(`${BOARD_URL}/view`, () => {
        calls.push('failed')
        return HttpResponse.error()
      }),
    )

    receive('card.updated')

    await waitFor(() => expect(calls).toEqual(['failed']))
    // Give the page the time to show the error, if it wanted to.
    await act(() => delay(50))
    expect(screen.getByText('First')).toBeDefined()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('shows what someone else changed', async () => {
    await openLiveBoard()
    saved.cards = [card('c1', 'Renamed by Sara', 2)]

    receive('card.updated')

    expect(await screen.findByText('Renamed by Sara')).toBeDefined()
  })

  it('changes the name of the browser tab when someone renames the board or the card', async () => {
    await openLiveBoard('/cards/c1')
    expect(document.title).toBe('First | Roadmap | Boardly')
    saved.title = 'Plan'
    saved.cards = [card('c1', 'Renamed by Sara', 2)]

    receive('board.updated')
    receive('card.updated')

    await waitFor(() =>
      expect(document.title).toBe('Renamed by Sara | Plan | Boardly'),
    )
  })

  it('hides what the user may not do any more when their role changes', async () => {
    await openLiveBoard()
    expect(screen.getByRole('button', { name: 'Board actions' })).toBeDefined()
    saved.permissions = ['board.view']

    receive('member.role_changed')

    await waitFor(() =>
      expect(
        screen.queryByRole('button', { name: 'Board actions' }),
      ).toBeNull(),
    )
    expect(screen.getByText('First')).toBeDefined()
  })

  it('shows a lost connection, and catches up when it is back', async () => {
    await openLiveBoard()

    act(() => FakeWebSocket.last().closeWith(1006))
    expect(screen.getByText('Connection lost. Reconnecting...')).toBeDefined()
    expect(screen.queryByText('Live')).toBeNull()
    // The board is still there to use.
    expect(screen.getByText('First')).toBeDefined()

    saved.cards.push(card('c2', 'Added while away'))
    await waitFor(() => expect(FakeWebSocket.all).toHaveLength(2), {
      timeout: 3000,
    })
    act(() => FakeWebSocket.last().message({ type: 'ready' }))

    expect(await screen.findByText('Added while away')).toBeDefined()
    expect(screen.getByText('Live')).toBeDefined()
    expect(screen.queryByText(/Reconnecting/)).toBeNull()
  })

  it('goes to the dashboard when someone deletes the board', async () => {
    await openLiveBoard()

    receive('board.deleted')

    expect(await screen.findByText('Dashboard')).toBeDefined()
    expect(await screen.findByText('This board was deleted.')).toBeDefined()
    expect(calls).toEqual([])
  })

  it('goes to the dashboard when the user cannot see the board any more', async () => {
    await openLiveBoard()

    act(() => FakeWebSocket.last().closeWith(4404))

    expect(await screen.findByText('Dashboard')).toBeDefined()
    expect(
      await screen.findByText('This board is no longer available.'),
    ).toBeDefined()
  })

  it('shows one message, not two, to the user who deletes the board', async () => {
    const user = userEvent.setup()
    // The event arrives before the answer to the request, as with the real API.
    server.use(
      http.delete(BOARD_URL, async () => {
        receive('board.deleted')
        await delay(50)
        return new HttpResponse(null, { status: 204 })
      }),
    )
    await openLiveBoard()

    await user.click(screen.getByRole('button', { name: 'Board actions' }))
    await user.click(
      await screen.findByRole('menuitem', { name: 'Delete board' }),
    )
    await user.click(
      await screen.findByRole('button', { name: 'Delete board' }),
    )

    expect(await screen.findByText('Board deleted.')).toBeDefined()
    expect(screen.getByText('Dashboard')).toBeDefined()
    expect(screen.queryByText('This board was deleted.')).toBeNull()
  })

  it('does not connect for a board that does not exist', async () => {
    const refuse = () =>
      HttpResponse.json(
        { error: { code: 'not_found', message: 'No.' } },
        { status: 404 },
      )
    server.use(
      http.get(BOARD_URL, refuse),
      http.get(`${BOARD_URL}/:part`, refuse),
    )
    renderBoard()

    expect(await screen.findByText('Board not found')).toBeDefined()
    expect(FakeWebSocket.all).toHaveLength(0)
  })

  it('disconnects when the user leaves the page', async () => {
    const page = await openLiveBoard()

    page.unmount()

    expect(FakeWebSocket.last().isClosedByPage).toBe(true)
  })

  it('keeps what the user is typing, and still notices the conflict', async () => {
    const user = userEvent.setup()
    const versionsSent: unknown[] = []
    server.use(
      http.patch(`${BOARD_URL}/cards/c1`, async ({ request }) => {
        versionsSent.push(((await request.json()) as BoardCard).version)
        return HttpResponse.json(
          { error: { code: 'conflict', message: 'Changed.' } },
          { status: 409 },
        )
      }),
    )
    await openLiveBoard('/cards/c1')
    await user.click(
      await screen.findByRole('button', { name: 'Edit title and description' }),
    )
    const title = screen.getByLabelText('Title')
    await user.clear(title)
    await user.type(title, 'My title')

    saved.cards = [card('c1', 'Title by Sara', 2)]
    receive('card.updated')
    // On the board behind the window.
    expect(await screen.findByText('Title by Sara')).toBeDefined()
    expect(screen.getByLabelText<HTMLInputElement>('Title').value).toBe(
      'My title',
    )

    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(
      await screen.findByText('Someone else changed this card'),
    ).toBeDefined()
    // The version the user started from. Sending 2 would silently replace Sara's title.
    expect(versionsSent).toEqual([1])
  })
})
