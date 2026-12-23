// @vitest-environment jsdom
// Adding cards (FR-CRD-01) and opening one in its own window (FR-CRD-03).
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
import { TITLE_MAX_LENGTH } from './title-schema'

startFakeApi()

const BOARD_ID = '11111111-1111-4111-8111-111111111111'
const BOARD_PATH = `/boards/${BOARD_ID}`
const BOARD_URL = `/api/v1${BOARD_PATH}`
const NOW = '2026-12-20T09:00:00Z'

const VIEWER: PermissionKey[] = ['board.view']
const EDITOR: PermissionKey[] = [...VIEWER, 'card.create']

function card(
  id: string,
  title: string,
  changes: Partial<BoardCard> = {},
): BoardCard {
  return {
    id,
    list_id: 'todo',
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

// A board with the lists "To do" and "Done". It keeps the cards that are added.
function fakeBoardApi({
  permissions = EDITOR,
  cards = [],
}: { permissions?: PermissionKey[]; cards?: BoardCard[] } = {}) {
  let allCards = cards
  const list = (id: string, title: string) => ({
    id,
    board_id: BOARD_ID,
    title,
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
      HttpResponse.json([list('todo', 'To do'), list('done', 'Done')]),
    ),
    http.get(`${BOARD_URL}/cards`, () => HttpResponse.json(allCards)),
    http.post(
      `${BOARD_URL}/lists/:listId/cards`,
      async ({ request, params }) => {
        const { title } = (await request.json()) as { title: string }
        const created = card(crypto.randomUUID(), title, {
          list_id: String(params.listId),
        })
        allCards = [...allCards, created]
        return HttpResponse.json(created, { status: 201 })
      },
    ),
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
  // "hidden" too: an open window hides the board from screen readers.
  await screen.findByRole('heading', { name: 'Roadmap', hidden: true })
  return router
}

function column(title: string) {
  return within(screen.getByRole('region', { name: title }))
}

function shownCards(listTitle: string) {
  return column(listTitle)
    .queryAllByRole('heading', { level: 3 })
    .map((heading) => heading.textContent)
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
})

describe('adding a card', () => {
  it('is not offered to a Viewer', async () => {
    fakeBoardApi({ permissions: VIEWER })
    await renderAt(BOARD_PATH)

    expect(screen.queryByRole('button', { name: 'Add card' })).toBeNull()
  })

  it('adds several cards in a row, to the right list', async () => {
    fakeBoardApi({ cards: [card('plan', 'Plan', { list_id: 'done' })] })
    const user = userEvent.setup()
    await renderAt(BOARD_PATH)

    await user.click(column('Done').getByRole('button', { name: 'Add card' }))
    // The field has the focus already, so typing works at once.
    await user.keyboard('Write{Enter}')
    await waitFor(() => expect(shownCards('Done')).toEqual(['Plan', 'Write']))
    const field = screen.getByLabelText<HTMLInputElement>('Card title')
    await waitFor(() => expect(field.value).toBe(''))
    expect(await screen.findByText('Card added.')).toBeTruthy()
    await user.keyboard('  Test  {Enter}')

    await waitFor(() =>
      expect(shownCards('Done')).toEqual(['Plan', 'Write', 'Test']),
    )
    expect(shownCards('To do')).toEqual([])
  })

  it('checks the title before sending it', async () => {
    fakeBoardApi()
    const user = userEvent.setup()
    await renderAt(BOARD_PATH)

    await user.click(column('To do').getByRole('button', { name: 'Add card' }))
    await user.keyboard('   {Enter}')
    expect(await screen.findByText('Enter a title.')).toBeTruthy()

    await user.click(screen.getByLabelText('Card title'))
    await user.paste('x'.repeat(TITLE_MAX_LENGTH + 1))
    expect(
      await screen.findByText(`Use at most ${TITLE_MAX_LENGTH} characters.`),
    ).toBeTruthy()
  })

  it('shows an error from the API and keeps the text', async () => {
    fakeBoardApi()
    const message = 'You do not have permission to do this.'
    server.use(
      http.post(`${BOARD_URL}/lists/:listId/cards`, () =>
        HttpResponse.json(
          {
            error: {
              code: 'forbidden',
              message,
              details: null,
              request_id: 'r1',
            },
          },
          { status: 403 },
        ),
      ),
    )
    const user = userEvent.setup()
    await renderAt(BOARD_PATH)

    await user.click(column('To do').getByRole('button', { name: 'Add card' }))
    await user.keyboard('Write{Enter}')

    expect(await screen.findByText(message)).toBeTruthy()
    expect(screen.getByLabelText<HTMLInputElement>('Card title').value).toBe(
      'Write',
    )
  })
})

describe('the card window', () => {
  it('shows all the details of the card, also to a Viewer', async () => {
    fakeBoardApi({
      permissions: VIEWER,
      cards: [
        card('write', 'Write', {
          description: 'First line\nSecond line',
          due_date: '2020-01-31',
          assignees: [{ id: 'sara', display_name: 'Sara Ali' }],
        }),
      ],
    })
    const user = userEvent.setup()
    const router = await renderAt(BOARD_PATH)

    await user.click(screen.getByRole('link', { name: 'Write' }))

    const dialog = await screen.findByRole('dialog', { name: 'Write' })
    expect(router.state.location.pathname).toBe(`${BOARD_PATH}/cards/write`)
    expect(dialog.textContent).toContain('In list: To do')
    expect(dialog.textContent).toContain('First line\nSecond line')
    expect(within(dialog).getByText('Overdue 31/01/2020')).toBeTruthy()
    expect(within(dialog).getByText('Sara Ali')).toBeTruthy()
  })

  it('says what is not filled in yet', async () => {
    fakeBoardApi({ cards: [card('write', 'Write')] })
    await renderAt(`${BOARD_PATH}/cards/write`)

    const dialog = await screen.findByRole('dialog', { name: 'Write' })
    expect(within(dialog).getByText('No description')).toBeTruthy()
    expect(within(dialog).getByText('No due date')).toBeTruthy()
    expect(within(dialog).getByText('Nobody')).toBeTruthy()
  })

  it('goes back to the board when closed, and focuses the card', async () => {
    fakeBoardApi({ cards: [card('write', 'Write')] })
    const user = userEvent.setup()
    const router = await renderAt('/boards', BOARD_PATH)

    await user.click(screen.getByRole('link', { name: 'Write' }))
    await screen.findByRole('dialog')
    await user.keyboard('{Escape}')

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(router.state.location.pathname).toBe(BOARD_PATH)
    await waitFor(() =>
      expect(document.activeElement).toBe(
        screen.getByRole('link', { name: 'Write' }),
      ),
    )
    // Closing left nothing extra in the history: one step back is the dashboard.
    await router.navigate(-1)
    expect(await screen.findByText('Dashboard')).toBeTruthy()
  })

  it('opens from a shared link, and closing it shows the board', async () => {
    fakeBoardApi({ cards: [card('write', 'Write')] })
    const user = userEvent.setup()
    // The page before the shared link must not be where closing leads.
    const router = await renderAt('/boards', `${BOARD_PATH}/cards/write`)

    const dialog = await screen.findByRole('dialog', { name: 'Write' })
    await user.click(within(dialog).getByRole('button', { name: 'Close' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(router.state.location.pathname).toBe(BOARD_PATH)
    expect(shownCards('To do')).toEqual(['Write'])
  })

  it('gives the browser tab the name of the card, and then of the board', async () => {
    fakeBoardApi({ cards: [card('write', 'Write')] })
    const user = userEvent.setup()
    await renderAt(`${BOARD_PATH}/cards/write`)
    expect(document.title).toBe('Write | Roadmap | Boardly')

    await user.keyboard('{Escape}')
    await waitFor(() => expect(document.title).toBe('Roadmap | Boardly'))
  })

  it('says "Card not found" for a deleted card or a wrong link', async () => {
    fakeBoardApi({ cards: [card('write', 'Write')] })
    const user = userEvent.setup()
    await renderAt(`${BOARD_PATH}/cards/gone`)

    expect(
      await screen.findByRole('dialog', { name: 'Card not found' }),
    ).toBeTruthy()
    expect(document.title).toBe('Card not found | Roadmap | Boardly')
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(shownCards('To do')).toEqual(['Write'])
  })
})
