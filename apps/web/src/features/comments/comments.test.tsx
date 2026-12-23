// @vitest-environment jsdom
// The comments in the card window (FR-CMT-01 to FR-CMT-04), with live updates (FR-RT-04).
import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import type { PermissionKey } from '@/features/board-view/board-view-api'
import { BoardPage } from '@/features/board-view/BoardPage'
import { CardWindow } from '@/features/board-view/CardWindow'
import { startSession } from '@/lib/session-store'
import { FakeWebSocket } from '@/test/fake-websocket'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import type { Comment } from './comments-api'

startFakeApi()

const BOARD_ID = '11111111-1111-4111-8111-111111111111'
const BOARD_URL = `/api/v1/boards/${BOARD_ID}`
const COMMENTS_URL = `${BOARD_URL}/cards/write/comments`
const NOW = '2026-12-20T09:00:00Z'
const PAGE_SIZE = 20
const SHORT_WAIT_MS = 100

const VIEWER: PermissionKey[] = ['board.view']
const EDITOR: PermissionKey[] = [
  ...VIEWER,
  'card.update',
  'comment.create',
  'comment.update_own',
  'comment.delete_own',
]
const ADMIN: PermissionKey[] = [...EDITOR, 'comment.delete_any']

// Hamza is logged in.
const HAMZA = { id: 'hamza', display_name: 'Hamza Naser' }
const SARA = { id: 'sara', display_name: 'Sara Ali' }

function comment(
  id: string,
  body: string,
  author: Comment['author'] = SARA,
): Comment {
  return {
    id,
    card_id: 'write',
    author,
    body,
    created_at: '2026-12-23T11:05:00Z',
    edited_at: null,
  }
}

// What the "API" has now, newest first. A test changes it, like another user would.
let saved: Comment[]
// The requests about comments, in order.
let calls: string[]

function fakeApi(permissions: PermissionKey[]) {
  const dates = { created_at: NOW, updated_at: NOW }
  server.use(
    http.get('/api/v1/users/me', () => HttpResponse.json(HAMZA)),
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
        ...dates,
        id: BOARD_ID,
        owner_id: 'sara',
        title: 'Roadmap',
        description: null,
        permissions,
      }),
    ),
    http.get(`${BOARD_URL}/members`, () => HttpResponse.json([])),
    http.get(`${BOARD_URL}/lists`, () =>
      HttpResponse.json([
        { ...dates, id: 'todo', board_id: BOARD_ID, title: 'To do' },
      ]),
    ),
    http.get(`${BOARD_URL}/cards`, () =>
      HttpResponse.json([
        {
          ...dates,
          id: 'write',
          list_id: 'todo',
          board_id: BOARD_ID,
          title: 'Write',
          description: null,
          due_date: null,
          version: 1,
          assignees: [],
        },
      ]),
    ),
    http.get(COMMENTS_URL, ({ request }) => {
      const before = new URL(request.url).searchParams.get('before')
      calls.push(before ? `GET before ${before}` : 'GET')
      const index = saved.findIndex((item) => item.id === before)
      if (before && index === -1) return refusal(404, 'Comment not found.')
      const rest = saved.slice(index + 1)
      return HttpResponse.json({
        comments: rest.slice(0, PAGE_SIZE),
        has_more: rest.length > PAGE_SIZE,
      })
    }),
    http.post(COMMENTS_URL, async ({ request }) => {
      calls.push('POST')
      const { body } = (await request.json()) as { body: string }
      const added = comment('new', body, HAMZA)
      saved = [added, ...saved]
      return HttpResponse.json(added, { status: 201 })
    }),
    http.patch(`${COMMENTS_URL}/:id`, async ({ request, params }) => {
      calls.push(`PATCH ${String(params.id)}`)
      const { body } = (await request.json()) as { body: string }
      saved = saved.map((item) =>
        item.id === params.id ? { ...item, body, edited_at: NOW } : item,
      )
      return HttpResponse.json(saved.find((item) => item.id === params.id))
    }),
    http.delete(`${COMMENTS_URL}/:id`, ({ params }) => {
      calls.push(`DELETE ${String(params.id)}`)
      saved = saved.filter((item) => item.id !== params.id)
      return new HttpResponse(null, { status: 204 })
    }),
  )
}

function refusal(status: number, message: string) {
  return HttpResponse.json(
    { error: { code: 'error', message, details: null, request_id: 'r1' } },
    { status },
  )
}

async function openCard(permissions: PermissionKey[] = EDITOR) {
  fakeApi(permissions)
  const router = createMemoryRouter(
    [
      {
        path: '/boards/:boardId',
        element: <BoardPage />,
        children: [{ path: 'cards/:cardId', element: <CardWindow /> }],
      },
    ],
    { initialEntries: [`/boards/${BOARD_ID}/cards/write`] },
  )
  renderWithQuery(<RouterProvider router={router} />)
  await screen.findByRole('heading', { name: 'Comments' })
  if (saved.length > 0) await screen.findByText(saved[0].body)
  else await screen.findByText('No comments yet')
  return userEvent.setup()
}

const newComment = () =>
  screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'Write a comment' })
const editBox = () =>
  screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'Edit comment' })
const isWindowOpen = () =>
  screen.queryByRole('dialog', { name: 'Write' }) !== null

// The row of a comment, found by its text.
function row(body: string) {
  const item = screen.getByText(body).closest('li')
  if (!item) throw new Error(`"${body}" is not in the list.`)
  return within(item)
}

function buttonsOf(body: string) {
  return row(body)
    .queryAllByRole('button')
    .map((button) => button.textContent)
}

function receive(event: 'comment.created' | 'comment.deleted', cardId: string) {
  act(() =>
    FakeWebSocket.last().message({
      event,
      board_id: BOARD_ID,
      payload: { card_id: cardId },
    }),
  )
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
  saved = []
  calls = []
})

describe('reading', () => {
  it('shows who wrote it and when, newest first', async () => {
    saved = [
      { ...comment('c2', 'Second'), edited_at: NOW },
      comment('c1', 'First', null),
    ]
    await openCard()

    const texts = screen
      .getAllByRole('listitem')
      .map((item) => item.textContent)
      .filter((text) => /First|Second/.test(text))
    expect(texts).toHaveLength(2)
    // 11:05 in UTC is 14:05 in Amman.
    expect(texts[0]).toContain('Sara Ali 23/12/2026 14:05 · edited')
    expect(texts[1]).toContain('Deleted user 23/12/2026 14:05')
    expect(texts[1]).not.toContain('edited')
  })

  it('loads the older comments page by page', async () => {
    saved = Array.from({ length: PAGE_SIZE + 2 }, (_, index) =>
      comment(`c${index}`, `Comment ${index}.`),
    )
    const user = await openCard()
    expect(screen.queryByText('Comment 20.')).toBeNull()

    await user.click(
      screen.getByRole('button', { name: 'Show older comments' }),
    )

    expect(await screen.findByText('Comment 21.')).toBeTruthy()
    expect(screen.getAllByText(/^Comment \d+\.$/)).toHaveLength(PAGE_SIZE + 2)
    expect(calls).toContain('GET before c19')
    expect(
      screen.queryByRole('button', { name: 'Show older comments' }),
    ).toBeNull()
  })

  it('can start again if the last comment it had was deleted', async () => {
    saved = Array.from({ length: PAGE_SIZE + 2 }, (_, index) =>
      comment(`c${index}`, `Comment ${index}.`),
    )
    const user = await openCard()
    // Deleted by someone else, and the live event did not reach us.
    saved = saved.filter((item) => item.id !== 'c19')

    await user.click(
      screen.getByRole('button', { name: 'Show older comments' }),
    )
    expect(await screen.findByText('Comment not found.')).toBeTruthy()
    // What we had is still there.
    expect(screen.getByText('Comment 0.')).toBeTruthy()
    await user.click(
      screen.getByRole('button', { name: 'Load the comments again' }),
    )

    expect(await screen.findByText('Comment 20.')).toBeTruthy()
    expect(screen.queryByText('Comment 19.')).toBeNull()
    expect(screen.queryByText('Comment not found.')).toBeNull()
  })
})

describe('which buttons are shown', () => {
  it.each([
    ['a Viewer', VIEWER, false, [], []],
    ['an Editor', EDITOR, true, ['Edit', 'Delete'], []],
    ['an Admin', ADMIN, true, ['Edit', 'Delete'], ['Delete']],
  ])('to %s', async (_, permissions, canWrite, onOwn, onOthers) => {
    saved = [comment('c2', 'Mine', HAMZA), comment('c1', 'Hers')]
    await openCard(permissions)

    const box = screen.queryByRole('textbox', { name: 'Write a comment' })
    expect(box !== null).toBe(canWrite)
    await waitFor(() => expect(buttonsOf('Mine')).toEqual(onOwn))
    expect(buttonsOf('Hers')).toEqual(onOthers)
  })

  it('no edit button on the comment of a deleted user', async () => {
    saved = [comment('c1', 'Old', null)]
    await openCard(ADMIN)

    expect(buttonsOf('Old')).toEqual(['Delete'])
  })
})

describe('writing a comment', () => {
  it('shows it on top, empties the box and says so', async () => {
    saved = [comment('c1', 'First')]
    const user = await openCard()

    await user.type(newComment(), '  Hello{Enter}there ')
    await user.click(screen.getByRole('button', { name: 'Comment' }))

    expect(await screen.findByText('Comment added.')).toBeTruthy()
    expect(saved[0].body).toBe('Hello\nthere')
    expect(row('First')).toBeTruthy()
    expect(newComment().value).toBe('')
  })

  it('refuses an empty comment without asking the API', async () => {
    const user = await openCard()

    await user.type(newComment(), '   ')
    await user.click(screen.getByRole('button', { name: 'Comment' }))

    expect(await screen.findByText('Write something first.')).toBeTruthy()
    expect(calls).not.toContain('POST')
  })

  it('keeps the text if the API refuses it', async () => {
    const user = await openCard()
    server.use(http.post(COMMENTS_URL, () => refusal(403, 'Not allowed.')))

    await user.type(newComment(), 'Hello')
    await user.click(screen.getByRole('button', { name: 'Comment' }))

    expect(await screen.findByText('Not allowed.')).toBeTruthy()
    expect(newComment().value).toBe('Hello')
  })
})

describe('text that is not sent yet', () => {
  it('is not lost by Escape or a click outside', async () => {
    const user = await openCard()
    await user.type(newComment(), 'Hello')

    await user.keyboard('{Escape}')
    await user.click(document.querySelector('[data-slot=dialog-overlay]')!)

    expect(isWindowOpen()).toBe(true)
    expect(newComment().value).toBe('Hello')
  })

  it('does not stop the window from closing when the box is empty', async () => {
    const user = await openCard()
    await user.type(newComment(), 'H{Backspace}')

    await user.keyboard('{Escape}')

    await waitFor(() => expect(isWindowOpen()).toBe(false))
  })
})

describe('editing a comment', () => {
  it('saves the new text and marks it as edited', async () => {
    saved = [comment('c1', 'Helo', HAMZA)]
    const user = await openCard()

    await user.click(await screen.findByRole('button', { name: 'Edit' }))
    expect(document.activeElement).toBe(editBox())
    await user.clear(editBox())
    await user.type(editBox(), 'Hello')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Comment saved.')).toBeTruthy()
    expect(row('Hello').getByText(/· edited/)).toBeTruthy()
    // The keyboard focus is back on the button.
    expect(document.activeElement?.textContent).toBe('Edit')
  })

  it('saves nothing if the text is the same', async () => {
    saved = [comment('c1', 'Hello', HAMZA)]
    const user = await openCard()

    await user.click(await screen.findByRole('button', { name: 'Edit' }))
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(row('Hello').queryByText(/edited/)).toBeNull()
    expect(calls).not.toContain('PATCH c1')
  })

  it('Escape cancels the edit and keeps the window open', async () => {
    saved = [comment('c1', 'Hello', HAMZA)]
    const user = await openCard()

    await user.click(await screen.findByRole('button', { name: 'Edit' }))
    await user.type(editBox(), ' you')
    await user.keyboard('{Escape}')

    expect(screen.queryByRole('textbox', { name: 'Edit comment' })).toBeNull()
    expect(row('Hello')).toBeTruthy()
    expect(isWindowOpen()).toBe(true)
  })
})

describe('deleting a comment', () => {
  it('asks first', async () => {
    saved = [comment('c2', 'Keep'), comment('c1', 'Remove')]
    const user = await openCard(ADMIN)

    await user.click(row('Remove').getByRole('button', { name: 'Delete' }))
    const dialog = within(
      await screen.findByRole('dialog', { name: 'Delete comment?' }),
    )
    expect(calls).not.toContain('DELETE c1')
    await user.click(dialog.getByRole('button', { name: 'Delete comment' }))

    expect(await screen.findByText('Comment deleted.')).toBeTruthy()
    expect(screen.queryByText('Remove')).toBeNull()
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: /Delete/ })).toBeNull(),
    )
    expect(row('Keep')).toBeTruthy()
    expect(isWindowOpen()).toBe(true)
  })

  it('shows an error from the API in the dialog', async () => {
    saved = [comment('c1', 'Mine', HAMZA)]
    const user = await openCard()
    server.use(
      http.delete(`${COMMENTS_URL}/:id`, () => refusal(403, 'Not allowed.')),
    )

    await user.click(await screen.findByRole('button', { name: 'Delete' }))
    await user.click(screen.getByRole('button', { name: 'Delete comment' }))

    expect(await screen.findByText('Not allowed.')).toBeTruthy()
  })
})

describe('live', () => {
  it('shows a comment of someone else, and keeps what I am typing', async () => {
    const user = await openCard()
    await user.type(newComment(), 'My ans')

    saved = [comment('c1', 'From Sara')]
    receive('comment.created', 'write')

    expect(await screen.findByText('From Sara')).toBeTruthy()
    expect(newComment().value).toBe('My ans')
  })

  it('closes my edit if the comment is deleted', async () => {
    saved = [comment('c1', 'Mine', HAMZA)]
    const user = await openCard()
    await user.click(await screen.findByRole('button', { name: 'Edit' }))

    saved = []
    receive('comment.deleted', 'write')

    expect(await screen.findByText('No comments yet')).toBeTruthy()
    // Nothing is left to protect, so the window can be closed.
    await user.keyboard('{Escape}')
    await waitFor(() => expect(isWindowOpen()).toBe(false))
  })

  it('loads nothing for a comment on another card', async () => {
    await openCard()
    calls = []

    receive('comment.created', 'another-card')
    // Time enough for a request to start. Without this, it would become one with the next.
    await new Promise((resolve) => setTimeout(resolve, SHORT_WAIT_MS))
    expect(calls).toEqual([])

    receive('comment.created', 'write')
    await waitFor(() => expect(calls).toEqual(['GET']))
  })
})
