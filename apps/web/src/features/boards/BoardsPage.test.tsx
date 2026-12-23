// @vitest-environment jsdom
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import type { Settings } from '@/features/settings/settings-options'
import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { startFakeApi, server } from '@/test/server'
import { resetSession } from '@/test/session'

import {
  BOARD_DESCRIPTION_MAX_LENGTH,
  BOARD_TITLE_MAX_LENGTH,
} from './board-schemas'
import type { BoardListItem } from './boards-api'
import { BoardsPage } from './BoardsPage'

startFakeApi()

const BOARDS_URL = '/api/v1/boards'
const SETTINGS_URL = '/api/v1/users/me/settings'

function board(changes: Partial<BoardListItem>): BoardListItem {
  return {
    id: crypto.randomUUID(),
    owner_id: crypto.randomUUID(),
    title: 'Roadmap',
    description: null,
    created_at: '2026-12-20T09:00:00Z',
    updated_at: '2026-12-20T09:00:00Z',
    role: 'owner',
    ...changes,
  }
}

// A fake API that holds the boards, like the real one: POST adds one.
function fakeBoardsApi(
  boards: BoardListItem[] = [],
  sort: Settings['dashboard_sort'] = 'last_activity',
) {
  const postBodies: unknown[] = []
  server.use(
    http.get(SETTINGS_URL, () =>
      HttpResponse.json({
        theme: 'system',
        time_zone: 'UTC',
        date_format: 'DD/MM/YYYY',
        dashboard_sort: sort,
      }),
    ),
    http.get(BOARDS_URL, () => HttpResponse.json(boards)),
    http.post(BOARDS_URL, async ({ request }) => {
      const body = (await request.json()) as {
        title: string
        description: string
      }
      postBodies.push(body)
      const created = board({
        title: body.title,
        description: body.description || null,
      })
      boards.push(created)
      return HttpResponse.json(created, { status: 201 })
    }),
  )
  return postBodies
}

// The boards are links, so the page needs a router around it.
function renderDashboard() {
  return renderWithQuery(
    <MemoryRouter>
      <BoardsPage />
    </MemoryRouter>,
  )
}

// The titles of the boards on the page, from top to bottom.
function boardTitles() {
  return screen
    .queryAllByRole('heading', { level: 3 })
    .map((heading) => heading.textContent)
}

async function openDialog(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: 'Create board' }))
  return screen.findByRole('dialog', { name: 'Create board' })
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
})

describe('BoardsPage', () => {
  it('shows placeholders while the boards load', async () => {
    fakeBoardsApi([board({})])
    server.use(
      http.get(BOARDS_URL, async () => {
        await delay('infinite')
      }),
    )
    renderDashboard()

    expect((await screen.findByRole('status')).textContent).toBe('Loading...')
  })

  it('shows each board with its description and my role on it', async () => {
    fakeBoardsApi([
      board({ title: 'Mine', description: 'My plans', role: 'owner' }),
      board({ title: 'Shared', role: 'viewer' }),
    ])
    renderDashboard()

    const mine = (await screen.findByRole('heading', { name: 'Mine' })).closest(
      'li',
    )!
    expect(within(mine).getByText('My plans')).toBeTruthy()
    expect(within(mine).getByText('Owner')).toBeTruthy()
    const shared = screen
      .getByRole('heading', { name: 'Shared' })
      .closest('li')!
    expect(within(shared).getByText('No description')).toBeTruthy()
    expect(within(shared).getByText('Viewer')).toBeTruthy()
  })

  it('links each board to its own page', async () => {
    const roadmap = board({ title: 'Roadmap' })
    fakeBoardsApi([roadmap])
    renderDashboard()

    const link = await screen.findByRole('link', { name: /Roadmap/ })
    expect(link.getAttribute('href')).toBe(`/boards/${roadmap.id}`)
  })

  it('uses the sort order from the settings', async () => {
    fakeBoardsApi(
      [
        board({ title: 'Zebra', updated_at: '2026-12-22T09:00:00Z' }),
        board({ title: 'Ant', updated_at: '2026-12-21T09:00:00Z' }),
      ],
      'name',
    )
    renderDashboard()

    await screen.findByText('Ant')
    expect(boardTitles()).toEqual(['Ant', 'Zebra'])
  })

  it('still shows the boards when the settings cannot be loaded', async () => {
    fakeBoardsApi([board({ title: 'Roadmap' })])
    server.use(http.get(SETTINGS_URL, () => HttpResponse.error()))
    renderDashboard()

    expect(await screen.findByText('Roadmap')).toBeTruthy()
  })

  it('says so when there are no boards', async () => {
    fakeBoardsApi()
    renderDashboard()

    expect(await screen.findByText('You have no boards yet')).toBeTruthy()
  })

  it('shows an error, and "Try again" loads the boards', async () => {
    fakeBoardsApi([board({ title: 'Roadmap' })])
    server.use(http.get(BOARDS_URL, () => HttpResponse.error(), { once: true }))
    const user = userEvent.setup()
    renderDashboard()

    expect(
      await screen.findByText('Cannot reach the server', { exact: false }),
    ).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('Roadmap')).toBeTruthy()
  })
})

describe('Sorting', () => {
  const boards = () => [
    board({ title: 'Zebra', updated_at: '2026-12-22T09:00:00Z' }),
    board({ title: 'Ant', updated_at: '2026-12-21T09:00:00Z' }),
  ]

  async function chooseName(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole('combobox', { name: 'Sort by' }))
    await user.click(await screen.findByRole('option', { name: 'Name' }))
  }

  it('changes the order at once and saves only that setting', async () => {
    fakeBoardsApi(boards())
    const saved: unknown[] = []
    server.use(
      http.patch(SETTINGS_URL, async ({ request }) => {
        saved.push(await request.json())
        await delay(100)
        return HttpResponse.json({
          theme: 'system',
          time_zone: 'UTC',
          date_format: 'DD/MM/YYYY',
          dashboard_sort: 'name',
        })
      }),
    )
    const user = userEvent.setup()
    renderDashboard()

    await chooseName(user)

    await waitFor(() => expect(boardTitles()).toEqual(['Ant', 'Zebra']))
    expect(screen.queryByText('Sort order saved.')).toBeNull()
    expect(await screen.findByText('Sort order saved.')).toBeTruthy()
    expect(boardTitles()).toEqual(['Ant', 'Zebra'])
    expect(saved).toEqual([{ dashboard_sort: 'name' }])
  })

  it('goes back to the old order when it cannot be saved', async () => {
    fakeBoardsApi(boards())
    server.use(http.patch(SETTINGS_URL, () => HttpResponse.error()))
    const user = userEvent.setup()
    renderDashboard()

    await chooseName(user)

    expect(
      await screen.findByText('Cannot reach the server', { exact: false }),
    ).toBeTruthy()
    expect(boardTitles()).toEqual(['Zebra', 'Ant'])
  })
})

describe('Search and groups', () => {
  it('shows only the boards that match, without the "new board" tile', async () => {
    fakeBoardsApi([
      board({ title: 'Roadmap' }),
      board({ title: 'Holiday', role: 'editor' }),
    ])
    const user = userEvent.setup()
    renderDashboard()

    await user.type(
      await screen.findByRole('searchbox', { name: 'Search your boards' }),
      'road',
    )

    expect(boardTitles()).toEqual(['Roadmap'])
    expect(
      screen.queryByRole('button', { name: 'Create a new board' }),
    ).toBeNull()
  })

  it('says so when no board matches, and shows all again when cleared', async () => {
    fakeBoardsApi([board({ title: 'Roadmap' })])
    const user = userEvent.setup()
    renderDashboard()
    const search = await screen.findByRole('searchbox')

    await user.type(search, 'zebra')
    expect(screen.getByRole('status').textContent).toBe(
      'No board matches your search.',
    )
    expect(boardTitles()).toEqual([])

    await user.clear(search)
    expect(boardTitles()).toEqual(['Roadmap'])
  })

  it('puts my own boards and the shared ones in two groups', async () => {
    fakeBoardsApi([
      board({ title: 'Shared', role: 'admin' }),
      board({ title: 'Mine', role: 'owner' }),
    ])
    renderDashboard()

    const own = (await screen.findByRole('heading', { name: 'Owned by you' }))
      .parentElement!
    const shared = screen.getByRole('heading', {
      name: 'Shared with you',
    }).parentElement!
    expect(within(own).getByRole('heading', { name: 'Mine' })).toBeTruthy()
    expect(within(shared).getByRole('heading', { name: 'Shared' })).toBeTruthy()
  })

  it('has no "Shared with you" when nobody shared a board', async () => {
    fakeBoardsApi([board({ title: 'Mine' })])
    renderDashboard()

    await screen.findByText('Mine')
    expect(screen.queryByText('Shared with you')).toBeNull()
  })
})

describe('Create board', () => {
  it('also opens from the tile after the last board', async () => {
    fakeBoardsApi([board({})])
    const user = userEvent.setup()
    renderDashboard()

    await user.click(
      await screen.findByRole('button', { name: 'Create a new board' }),
    )

    expect(
      await screen.findByRole('dialog', { name: 'Create board' }),
    ).toBeTruthy()
  })

  it('creates the board, closes the dialog and shows the new board', async () => {
    const postBodies = fakeBoardsApi()
    const user = userEvent.setup()
    renderDashboard()
    await screen.findByText('You have no boards yet')

    await openDialog(user)
    await user.type(screen.getByLabelText('Title'), '  Capstone  ')
    await user.type(
      screen.getByLabelText('Description (optional)'),
      'My internship project',
    )
    await user.click(screen.getByRole('button', { name: 'Create' }))

    expect(await screen.findByText('Board created.')).toBeTruthy()
    expect(
      await screen.findByRole('heading', { name: 'Capstone' }),
    ).toBeTruthy()
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(postBodies).toEqual([
      { title: 'Capstone', description: 'My internship project' },
    ])
  })

  it('does not send an empty title', async () => {
    const postBodies = fakeBoardsApi()
    const user = userEvent.setup()
    renderDashboard()

    await openDialog(user)
    await user.type(screen.getByLabelText('Title'), '   ')
    await user.click(screen.getByRole('button', { name: 'Create' }))

    expect((await screen.findByText('Enter a title.')).id).toBe(
      'board-title-error',
    )
    expect(postBodies).toEqual([])
  })

  it('does not send a title or a description that is too long', async () => {
    const postBodies = fakeBoardsApi()
    const user = userEvent.setup()
    renderDashboard()

    await openDialog(user)
    await user.click(screen.getByLabelText('Title'))
    await user.paste('a'.repeat(BOARD_TITLE_MAX_LENGTH + 1))
    await user.click(screen.getByLabelText('Description (optional)'))
    await user.paste('a'.repeat(BOARD_DESCRIPTION_MAX_LENGTH + 1))
    await user.click(screen.getByRole('button', { name: 'Create' }))

    expect(await screen.findByText('Use at most 200 characters.')).toBeTruthy()
    expect(screen.getByText('Use at most 2000 characters.').id).toBe(
      'board-description-error',
    )
    expect(postBodies).toEqual([])
  })

  it('keeps the dialog and the text open when the server refuses', async () => {
    fakeBoardsApi()
    server.use(
      http.post(BOARDS_URL, () =>
        HttpResponse.json(
          {
            error: {
              code: 'forbidden',
              message: 'You do not have permission to do this.',
              details: null,
              request_id: 'r1',
            },
          },
          { status: 403 },
        ),
      ),
    )
    const user = userEvent.setup()
    renderDashboard()

    const dialog = await openDialog(user)
    await user.type(screen.getByLabelText('Title'), 'Capstone')
    await user.click(screen.getByRole('button', { name: 'Create' }))

    expect(
      await within(dialog).findByText('You do not have permission to do this.'),
    ).toBeTruthy()
    expect(screen.getByLabelText<HTMLInputElement>('Title').value).toBe(
      'Capstone',
    )
  })

  it('starts empty again after it was cancelled', async () => {
    fakeBoardsApi()
    const user = userEvent.setup()
    renderDashboard()

    await openDialog(user)
    await user.type(screen.getByLabelText('Title'), 'Draft')
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    await openDialog(user)

    expect(screen.getByLabelText<HTMLInputElement>('Title').value).toBe('')
  })
})
