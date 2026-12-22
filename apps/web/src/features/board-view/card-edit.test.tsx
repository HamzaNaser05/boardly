// @vitest-environment jsdom
// Editing a card in its window: title and description (FR-CRD-04), due date (FR-CRD-05), and
// two people saving the same card (FR-CRD-08).
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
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
import { CARD_DESCRIPTION_MAX_LENGTH } from './card-schema'
import { CardWindow } from './CardWindow'

startFakeApi()

const BOARD_ID = '11111111-1111-4111-8111-111111111111'
const BOARD_PATH = `/boards/${BOARD_ID}`
const BOARD_URL = `/api/v1${BOARD_PATH}`
const NOW = '2026-12-20T09:00:00Z'

const VIEWER: PermissionKey[] = ['board.view']
const EDITOR: PermissionKey[] = [...VIEWER, 'card.update']

function apiError(status: number, code: string, message: string) {
  return HttpResponse.json(
    { error: { code, message, details: null, request_id: 'r1' } },
    { status },
  )
}

// A board with one card. Like the real API, it refuses an edit with an old version.
function fakeBoardApi(
  changes: Partial<BoardCard> = {},
  permissions: PermissionKey[] = EDITOR,
) {
  let card: BoardCard = {
    id: 'write',
    list_id: 'todo',
    board_id: BOARD_ID,
    title: 'Write',
    description: 'Old text',
    due_date: null,
    version: 1,
    assignees: [],
    created_at: NOW,
    updated_at: NOW,
    ...changes,
  }
  // The body of every edit the page sent, accepted or not.
  const sent: unknown[] = []
  const save = (values: Partial<BoardCard>) => {
    card = { ...card, ...values, version: card.version + 1 }
  }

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
        {
          id: 'todo',
          board_id: BOARD_ID,
          title: 'To do',
          created_at: NOW,
          updated_at: NOW,
        },
      ]),
    ),
    http.get(`${BOARD_URL}/cards`, () => HttpResponse.json([card])),
    http.patch(`${BOARD_URL}/cards/write`, async ({ request }) => {
      const body = (await request.json()) as Partial<BoardCard>
      sent.push(body)
      if (body.version !== card.version) {
        return apiError(409, 'conflict', 'The card was changed.')
      }
      const { description } = body
      save(
        description === undefined
          ? body
          : { ...body, description: description || null },
      )
      return HttpResponse.json(card)
    }),
  )
  return {
    sent,
    current: () => card,
    // Another person saves the card.
    someoneElseSaves: save,
  }
}

// Opens the card window and gives what is needed to use it.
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
    { initialEntries: [`${BOARD_PATH}/cards/write`] },
  )
  renderWithQuery(<RouterProvider router={router} />)
  const dialog = within(await screen.findByRole('dialog'))
  return { user, dialog }
}

type OpenCard = Awaited<ReturnType<typeof openCard>>

async function editText({ user, dialog }: OpenCard) {
  await user.click(
    dialog.getByRole('button', { name: 'Edit title and description' }),
  )
  return {
    title: dialog.getByLabelText<HTMLInputElement>('Title'),
    description: dialog.getByLabelText<HTMLTextAreaElement>(
      'Description (optional)',
    ),
  }
}

async function replaceText(
  { user }: OpenCard,
  field: HTMLElement,
  text: string,
) {
  await user.clear(field)
  await user.type(field, text)
}

const save = ({ user, dialog }: OpenCard) =>
  user.click(dialog.getByRole('button', { name: 'Save' }))

beforeEach(() => {
  resetSession()
  startSession('token-123')
})

it('gives a Viewer nothing to edit', async () => {
  fakeBoardApi({}, VIEWER)
  const { dialog } = await openCard()

  // The only button closes the window.
  expect(dialog.getAllByRole('button').map((b) => b.textContent)).toEqual([
    'Close',
  ])
})

describe('editing the title and description', () => {
  it('shows the new texts and gives the focus back to the button', async () => {
    fakeBoardApi()
    const open = await openCard()

    const fields = await editText(open)
    expect(document.activeElement).toBe(fields.title)
    expect(fields.description.value).toBe('Old text')
    await replaceText(open, fields.title, 'Write docs')
    await replaceText(open, fields.description, 'New text')
    await save(open)

    expect(
      await open.dialog.findByRole('heading', { name: 'Write docs' }),
    ).toBeTruthy()
    expect(open.dialog.getByText('New text')).toBeTruthy()
    expect(await screen.findByText('Card saved.')).toBeTruthy()
    expect(document.activeElement).toBe(
      open.dialog.getByRole('button', { name: 'Edit title and description' }),
    )
  })

  it('sends only what changed, and an empty description removes it', async () => {
    const api = fakeBoardApi()
    const open = await openCard()

    const fields = await editText(open)
    await open.user.clear(fields.description)
    await save(open)

    expect(await open.dialog.findByText('No description')).toBeTruthy()
    expect(api.sent).toEqual([{ version: 1, description: '' }])
  })

  it('sends nothing when nothing changed', async () => {
    const api = fakeBoardApi()
    const open = await openCard()

    await editText(open)
    await save(open)

    await waitFor(() =>
      expect(open.dialog.queryByLabelText('Title')).toBeNull(),
    )
    expect(api.sent).toEqual([])
  })

  it('checks the limits before sending', async () => {
    const api = fakeBoardApi()
    const open = await openCard()

    const fields = await editText(open)
    await open.user.clear(fields.title)
    await open.user.clear(fields.description)
    await open.user.click(fields.description)
    await open.user.paste('x'.repeat(CARD_DESCRIPTION_MAX_LENGTH + 1))
    await save(open)

    expect(await open.dialog.findByText('Enter a title.')).toBeTruthy()
    expect(
      open.dialog.getByText(
        `Use at most ${CARD_DESCRIPTION_MAX_LENGTH} characters.`,
      ),
    ).toBeTruthy()
    expect(api.sent).toEqual([])
  })

  it('cancels with Escape, and keeps the window open', async () => {
    const api = fakeBoardApi()
    const open = await openCard()

    const fields = await editText(open)
    await open.user.type(fields.title, ' more')
    await open.user.keyboard('{Escape}')

    expect(open.dialog.getByRole('heading', { name: 'Write' })).toBeTruthy()
    expect(api.sent).toEqual([])
    // Not editing any more, so now Escape closes the window.
    await open.user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })

  it('shows an error from the API and keeps the text', async () => {
    fakeBoardApi()
    const message = 'You do not have permission to do this.'
    server.use(
      http.patch(`${BOARD_URL}/cards/write`, () =>
        apiError(403, 'forbidden', message),
      ),
    )
    const open = await openCard()

    const fields = await editText(open)
    await replaceText(open, fields.title, 'Mine')
    await save(open)

    expect(await open.dialog.findByText(message)).toBeTruthy()
    expect(fields.title.value).toBe('Mine')
  })
})

describe('when someone else saves the card first', () => {
  it('saves nothing, shows the new version and keeps my text', async () => {
    const api = fakeBoardApi()
    const open = await openCard()

    const fields = await editText(open)
    await replaceText(open, fields.title, 'Mine')
    api.someoneElseSaves({ title: 'Theirs', description: 'Their text' })
    await save(open)

    const alert = await open.dialog.findByRole('alert')
    expect(alert.textContent).toContain('Someone else changed this card')
    expect(within(alert).getByText('Theirs')).toBeTruthy()
    expect(api.current().title).toBe('Theirs')
    expect(fields.title.value).toBe('Mine')
    // I did not touch this field, so it shows their text.
    expect(fields.description.value).toBe('Their text')
  })

  it('replaces only what I changed when I save again', async () => {
    const api = fakeBoardApi()
    const open = await openCard()

    const fields = await editText(open)
    await replaceText(open, fields.title, 'Mine')
    api.someoneElseSaves({ title: 'Theirs', description: 'Their text' })
    await save(open)
    await open.dialog.findByRole('alert')
    await save(open)

    expect(
      await open.dialog.findByRole('heading', { name: 'Mine' }),
    ).toBeTruthy()
    expect(api.sent).toEqual([
      { version: 1, title: 'Mine' },
      { version: 2, title: 'Mine' },
    ])
    expect(api.current().description).toBe('Their text')
  })

  it('also notices when the page already loaded their version', async () => {
    const api = fakeBoardApi()
    const open = await openCard()

    const fields = await editText(open)
    await replaceText(open, fields.title, 'Mine')
    api.someoneElseSaves({ description: 'Their text' })
    // Coming back to the browser tab loads the cards again.
    fireEvent(window, new Event('visibilitychange'))
    await waitFor(() => expect(fields.description.value).toBe('Their text'))
    await save(open)

    // Not saved silently: the version from when I started was sent.
    expect(await open.dialog.findByRole('alert')).toBeTruthy()
    expect(api.current().title).toBe('Write')
  })

  it('works the same for the due date', async () => {
    const api = fakeBoardApi()
    const open = await openCard()

    await open.user.click(
      open.dialog.getByRole('button', { name: 'Set due date' }),
    )
    fireEvent.change(open.dialog.getByLabelText('Due date'), {
      target: { value: '2999-01-31' },
    })
    api.someoneElseSaves({ due_date: '2999-05-20' })
    await save(open)

    const alert = await open.dialog.findByRole('alert')
    expect(alert.textContent).toContain('The due date is now: 20/05/2999.')
    await save(open)
    expect(await open.dialog.findByText('Due 31/01/2999')).toBeTruthy()
  })
})

describe('editing the due date', () => {
  it('sets it, then removes it', async () => {
    const api = fakeBoardApi()
    const open = await openCard()

    await open.user.click(
      open.dialog.getByRole('button', { name: 'Set due date' }),
    )
    // Nothing to remove yet.
    expect(open.dialog.queryByRole('button', { name: 'Remove' })).toBeNull()
    fireEvent.change(open.dialog.getByLabelText('Due date'), {
      target: { value: '2999-01-31' },
    })
    await save(open)
    expect(await open.dialog.findByText('Due 31/01/2999')).toBeTruthy()
    expect(await screen.findByText('Due date saved.')).toBeTruthy()

    const change = open.dialog.getByRole('button', { name: 'Change due date' })
    expect(document.activeElement).toBe(change)
    await open.user.click(change)
    await open.user.click(open.dialog.getByRole('button', { name: 'Remove' }))
    expect(await open.dialog.findByText('No due date')).toBeTruthy()
    expect(await screen.findByText('Due date removed.')).toBeTruthy()

    expect(api.sent).toEqual([
      { version: 1, due_date: '2999-01-31' },
      { version: 2, due_date: null },
    ])
  })

  it('does not save an empty date', async () => {
    const api = fakeBoardApi()
    const open = await openCard()

    await open.user.click(
      open.dialog.getByRole('button', { name: 'Set due date' }),
    )
    await save(open)

    expect(open.dialog.getByLabelText('Due date')).toBeTruthy()
    expect(api.sent).toEqual([])
  })

  it('edits one part at a time', async () => {
    fakeBoardApi()
    const open = await openCard()

    await editText(open)

    expect(
      open.dialog.queryByRole('button', { name: 'Set due date' }),
    ).toBeNull()
  })
})
