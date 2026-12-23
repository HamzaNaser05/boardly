// @vitest-environment jsdom
import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { BoardPage } from '@/features/board-view/BoardPage'
import { CardWindow } from '@/features/board-view/CardWindow'
import { startSession } from '@/lib/session-store'
import { FakeWebSocket } from '@/test/fake-websocket'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import type { AdminBoard } from './admin-api'
import { BoardsAdminPage } from './BoardsAdminPage'
import { RequirePermission } from './RequirePermission'

startFakeApi()

const BOARDS_URL = '/api/v1/admin/boards'
const NOW = '2026-12-19T22:30:00Z'

function board(title: string, changes: Partial<AdminBoard> = {}): AdminBoard {
  return {
    id: `id-${title}`,
    title,
    created_at: NOW,
    owner: { id: 'sara', display_name: 'Sara' },
    member_count: 3,
    card_count: 12,
    ...changes,
  }
}

function logInWith(...permissions: string[]) {
  server.use(
    http.get('/api/v1/users/me', () =>
      HttpResponse.json({ id: 'root', display_name: 'Root', permissions }),
    ),
  )
}

// The fake API answers with these boards, and `older` after "Show more". Returns what it was asked.
function answerWith(newest: AdminBoard[], older?: AdminBoard[]) {
  const asked: string[] = []
  server.use(
    http.get(BOARDS_URL, ({ request }) => {
      const params = new URL(request.url).searchParams
      asked.push(params.toString())
      const isOlder = params.has('before')
      return HttpResponse.json({
        boards: isOlder ? older : newest,
        has_more: !isOlder && older !== undefined,
      })
    }),
  )
  return asked
}

function showPage(path = '/admin/boards') {
  const router = createMemoryRouter(
    [
      {
        element: <RequirePermission permission="board.view" />,
        children: [{ path: '/admin/boards', element: <BoardsAdminPage /> }],
      },
      { path: '/boards', element: <p>Dashboard</p> },
      {
        path: '/boards/:boardId',
        element: <BoardPage />,
        children: [{ path: 'cards/:cardId', element: <CardWindow /> }],
      },
    ],
    { initialEntries: [path] },
  )
  renderWithQuery(<RouterProvider router={router} />)
  return router
}

const searchBox = () =>
  screen.findByRole<HTMLInputElement>('searchbox', {
    name: 'Search by title or owner',
  })

beforeEach(() => {
  resetSession()
  startSession('token-123')
  logInWith('board.view', 'activity.read')
  server.use(
    http.get('/api/v1/users/me/settings', () =>
      HttpResponse.json({
        theme: 'light',
        time_zone: 'Asia/Amman',
        date_format: 'DD/MM/YYYY',
        dashboard_sort: 'name',
      }),
    ),
  )
})

describe('the list', () => {
  it('needs the permission, and does not ask for the boards without it', async () => {
    logInWith('user.view')
    const asked = answerWith([])
    showPage()
    expect(
      await screen.findByText("You don't have access to this page."),
    ).toBeTruthy()
    expect(asked).toEqual([])
  })

  it('shows the owner, the numbers and the day in the time zone of the user', async () => {
    answerWith([
      board('Roadmap'),
      board('Tiny', { member_count: 1, card_count: 1 }),
    ])
    showPage()
    expect(await screen.findByText('Roadmap')).toBeTruthy()
    const [first, second] = screen.getAllByRole('listitem')
    // Already the 20th in Amman.
    expect(first.textContent).toContain(
      'Owner: Sara · 3 members · 12 cards · Created 20/12/2026',
    )
    expect(second.textContent).toContain('1 member · 1 card ·')
    expect(
      within(first).getByRole('link', { name: 'See activity: Roadmap' }),
    ).toHaveProperty(
      'href',
      expect.stringMatching(/\/admin\/activity\?board_id=id-Roadmap$/),
    )
  })

  it('has no link to the activity without that permission', async () => {
    logInWith('board.view')
    answerWith([board('Roadmap')])
    showPage()
    expect(await screen.findByText('Roadmap')).toBeTruthy()
    expect(screen.queryByText('See activity')).toBeNull()
  })

  it('loads the older boards after the last one', async () => {
    const asked = answerWith([board('New')], [board('Old')])
    const user = userEvent.setup()
    showPage()
    await user.click(await screen.findByRole('button', { name: 'Show more' }))
    expect(await screen.findByText('Old')).toBeTruthy()
    expect(screen.getByText('New')).toBeTruthy()
    expect(asked).toEqual(['', 'before=id-New'])
    expect(screen.queryByRole('button', { name: 'Show more' })).toBeNull()
  })

  it('says so when there is nothing, and when it fails', async () => {
    answerWith([])
    const user = userEvent.setup()
    showPage()
    expect(await screen.findByText('There are no boards yet.')).toBeTruthy()

    server.use(http.get(BOARDS_URL, () => HttpResponse.error()))
    await user.type(await searchBox(), 'x')
    expect((await screen.findByRole('alert')).textContent).toContain(
      'Cannot reach the server',
    )
    answerWith([])
    await user.click(
      screen.getByRole('button', { name: 'Load the boards again' }),
    )
    expect(
      await screen.findByText('No board matches your search.'),
    ).toBeTruthy()
  })
})

describe('the search', () => {
  it('asks once, after the typing, and is kept in the address', async () => {
    const asked = answerWith([board('Roadmap')])
    const user = userEvent.setup()
    const router = showPage()
    await user.type(await searchBox(), 'road ')
    await waitFor(() => expect(asked).toEqual(['', 'search=road']))
    expect(router.state.location.search).toBe('?search=road+')
    // Typing adds no steps to the history: Back leaves the page.
    expect(router.state.historyAction).toBe('REPLACE')

    await user.clear(await searchBox())
    expect(router.state.location.search).toBe('')
  })

  it('starts with the search of the address', async () => {
    const asked = answerWith([board('Roadmap')])
    showPage('/admin/boards?search=road')
    expect((await searchBox()).value).toBe('road')
    expect(await screen.findByText('Roadmap')).toBeTruthy()
    expect(asked).toEqual(['search=road'])
  })
})

describe('a board opened from the list', () => {
  const API = '/api/v1/boards/id-Roadmap'
  const dates = { created_at: NOW, updated_at: NOW }

  async function openBoard(user: ReturnType<typeof userEvent.setup>) {
    answerWith([board('Roadmap')])
    server.use(
      http.get(API, () =>
        HttpResponse.json({
          ...dates,
          id: 'id-Roadmap',
          owner_id: 'sara',
          title: 'Roadmap',
          description: null,
          permissions: ['board.view', 'board.delete'],
        }),
      ),
      http.get(`${API}/lists`, () =>
        HttpResponse.json([
          { ...dates, id: 'todo', board_id: 'id-Roadmap', title: 'To do' },
        ]),
      ),
      http.get(`${API}/cards`, () =>
        HttpResponse.json([
          {
            ...dates,
            id: 'c1',
            board_id: 'id-Roadmap',
            list_id: 'todo',
            title: 'Write',
            description: null,
            due_date: null,
            version: 1,
            assignees: [],
          },
        ]),
      ),
      http.get(`${API}/members`, () => HttpResponse.json([])),
      http.delete(API, () => new HttpResponse(null, { status: 204 })),
    )
    const router = showPage('/admin/boards?search=road')
    await user.click(await screen.findByRole('link', { name: 'Roadmap' }))
    await screen.findByText('Write')
    return router
  }
  const listAddress = (router: ReturnType<typeof showPage>) =>
    router.state.location.pathname + router.state.location.search

  it('leads back to the list with the same search, also after opening a card', async () => {
    const user = userEvent.setup()
    const router = await openBoard(user)
    await user.click(screen.getByRole('link', { name: 'Write' }))
    await screen.findByRole('dialog')
    // Behind the window, so hidden from screen readers. It must not change to "Your boards".
    expect(screen.getByText('All boards')).toBeTruthy()
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

    await user.click(screen.getByRole('link', { name: 'All boards' }))
    expect(listAddress(router)).toBe('/admin/boards?search=road')
    expect((await searchBox()).value).toBe('road')
  })

  it('goes back to the list after deleting it, without the deleted board', async () => {
    const user = userEvent.setup()
    const router = await openBoard(user)
    await user.click(screen.getByRole('button', { name: 'Board actions' }))
    await user.click(screen.getByRole('menuitem', { name: 'Delete board' }))
    // The list still has the board in the cache: it must not be shown again.
    // So this answer waits until we have looked at the page.
    let showAnswer = () => {}
    const looked = new Promise<void>((resolve) => (showAnswer = resolve))
    server.use(
      http.get(BOARDS_URL, async () => {
        await looked
        return HttpResponse.json({ boards: [], has_more: false })
      }),
    )
    await user.click(
      within(screen.getByRole('dialog')).getByRole('button', {
        name: 'Delete board',
      }),
    )
    await waitFor(() =>
      expect(listAddress(router)).toBe('/admin/boards?search=road'),
    )
    await searchBox()
    expect(screen.queryByText('Roadmap')).toBeNull()
    showAnswer()
    expect(
      await screen.findByText('No board matches your search.'),
    ).toBeTruthy()
  })

  it('goes back to the list when somebody else deletes it', async () => {
    const router = await openBoard(userEvent.setup())
    await waitFor(() => expect(FakeWebSocket.all).toHaveLength(1))
    act(() =>
      FakeWebSocket.last().message({
        event: 'board.deleted',
        board_id: 'id-Roadmap',
        payload: {},
      }),
    )
    await waitFor(() =>
      expect(listAddress(router)).toBe('/admin/boards?search=road'),
    )
  })
})
