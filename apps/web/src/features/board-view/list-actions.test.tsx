// @vitest-environment jsdom
// Adding, renaming and deleting lists on the board page (FR-LST-01 to FR-LST-03).
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import type { PermissionKey } from './board-view-api'
import { BoardPage } from './BoardPage'
import { TITLE_MAX_LENGTH } from './title-schema'

startFakeApi()

const BOARD_ID = '11111111-1111-4111-8111-111111111111'
const BOARD_URL = `/api/v1/boards/${BOARD_ID}`
const NOW = '2026-12-20T09:00:00Z'

const VIEWER: PermissionKey[] = ['board.view']
const EDITOR: PermissionKey[] = [...VIEWER, 'list.create', 'list.update']
const ADMIN: PermissionKey[] = [...EDITOR, 'list.delete']

// A fake API that holds the lists and cards, like the real one. `cards` is a card title and
// the title of its list.
function fakeBoardApi({
  permissions = ADMIN,
  titles = [],
  cards = [],
}: {
  permissions?: PermissionKey[]
  titles?: string[]
  cards?: [title: string, listTitle: string][]
} = {}) {
  const makeList = (title: string) => ({
    id: `id-of-${title}`,
    board_id: BOARD_ID,
    title,
    created_at: NOW,
    updated_at: NOW,
  })
  let lists = titles.map(makeList)
  let allCards = cards.map(([title, listTitle]) => ({
    id: `id-of-${title}`,
    list_id: `id-of-${listTitle}`,
    board_id: BOARD_ID,
    title,
    description: null,
    due_date: null,
    version: 1,
    assignees: [],
    created_at: NOW,
    updated_at: NOW,
  }))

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
    http.get(`${BOARD_URL}/cards`, () => HttpResponse.json(allCards)),
    http.get(`${BOARD_URL}/lists`, () => HttpResponse.json(lists)),
    http.post(`${BOARD_URL}/lists`, async ({ request }) => {
      const { title } = (await request.json()) as { title: string }
      const created = makeList(title)
      lists = [...lists, created]
      return HttpResponse.json(created, { status: 201 })
    }),
    http.patch(`${BOARD_URL}/lists/:id`, async ({ request, params }) => {
      const { title } = (await request.json()) as { title: string }
      lists = lists.map((list) =>
        list.id === params.id ? { ...list, title } : list,
      )
      return HttpResponse.json(lists.find((list) => list.id === params.id))
    }),
    http.delete(`${BOARD_URL}/lists/:id`, ({ params }) => {
      lists = lists.filter((list) => list.id !== params.id)
      allCards = allCards.filter((card) => card.list_id !== params.id)
      return new HttpResponse(null, { status: 204 })
    }),
  )
}

// The next change to a list is refused, like the real API does.
function refuseNext(method: 'post' | 'patch' | 'delete', message: string) {
  const url = method === 'post' ? '/lists' : '/lists/:id'
  server.use(
    http[method](
      BOARD_URL + url,
      () =>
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
      { once: true },
    ),
  )
}

async function renderBoard() {
  renderWithQuery(
    <MemoryRouter initialEntries={[`/boards/${BOARD_ID}`]}>
      <Routes>
        <Route path="/boards/:boardId" element={<BoardPage />} />
      </Routes>
    </MemoryRouter>,
  )
  await screen.findByRole('heading', { level: 1, name: 'Roadmap' })
}

// The list titles on the page, from left to right.
function shownLists() {
  return screen
    .queryAllByRole('heading', { level: 2 })
    .map((heading) => heading.textContent)
}

async function chooseInMenu(
  user: ReturnType<typeof userEvent.setup>,
  listTitle: string,
  action: 'Rename' | 'Delete',
) {
  await user.click(
    screen.getByRole('button', { name: `Actions for ${listTitle}` }),
  )
  await user.click(await screen.findByRole('menuitem', { name: action }))
  return screen.findByRole('dialog')
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
})

describe('which actions are shown', () => {
  it('shows a Viewer no action at all', async () => {
    fakeBoardApi({ permissions: VIEWER, titles: ['To do'] })
    await renderBoard()

    expect(shownLists()).toEqual(['To do'])
    // Only the window with the members, which everyone may open.
    const buttons = screen.getAllByRole('button')
    expect(buttons.map((button) => button.getAttribute('aria-label'))).toEqual([
      'Members (0)',
    ])
  })

  it('lets an Editor add and rename, but not delete', async () => {
    fakeBoardApi({ permissions: EDITOR, titles: ['To do'] })
    const user = userEvent.setup()
    await renderBoard()

    expect(screen.getByRole('button', { name: 'Add list' })).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'Actions for To do' }))
    const items = await screen.findAllByRole('menuitem')
    expect(items.map((item) => item.textContent)).toEqual(['Rename'])
  })

  it('lets an Admin delete too', async () => {
    fakeBoardApi({ permissions: ADMIN, titles: ['To do'] })
    const user = userEvent.setup()
    await renderBoard()

    await user.click(screen.getByRole('button', { name: 'Actions for To do' }))
    const items = await screen.findAllByRole('menuitem')
    expect(items.map((item) => item.textContent)).toEqual(['Rename', 'Delete'])
  })
})

describe('adding a list', () => {
  it('adds several lists one after the other, on an empty board', async () => {
    fakeBoardApi()
    const user = userEvent.setup()
    await renderBoard()

    await user.click(screen.getByRole('button', { name: 'Add list' }))
    // The field has the focus already, so typing works at once.
    await user.keyboard('To do{Enter}')
    await waitFor(() => expect(shownLists()).toEqual(['To do']))
    const field = screen.getByLabelText<HTMLInputElement>('List title')
    await waitFor(() => expect(field.value).toBe(''))
    expect(await screen.findByText('List added.')).toBeTruthy()
    await user.keyboard('  Done  {Enter}')

    await waitFor(() => expect(shownLists()).toEqual(['To do', 'Done']))
  })

  it('checks the title before sending it', async () => {
    fakeBoardApi()
    const user = userEvent.setup()
    await renderBoard()

    await user.click(screen.getByRole('button', { name: 'Add list' }))
    await user.keyboard('   {Enter}')
    expect(await screen.findByText('Enter a title.')).toBeTruthy()

    await user.click(screen.getByLabelText('List title'))
    await user.paste('x'.repeat(TITLE_MAX_LENGTH + 1))
    expect(
      await screen.findByText(`Use at most ${TITLE_MAX_LENGTH} characters.`),
    ).toBeTruthy()
  })

  it('shows an error from the API and keeps the text', async () => {
    fakeBoardApi()
    refuseNext('post', 'You do not have permission to do this.')
    const user = userEvent.setup()
    await renderBoard()

    await user.click(screen.getByRole('button', { name: 'Add list' }))
    await user.keyboard('To do{Enter}')

    expect(
      await screen.findByText('You do not have permission to do this.'),
    ).toBeTruthy()
    expect(screen.getByLabelText<HTMLInputElement>('List title').value).toBe(
      'To do',
    )
  })

  it('closes with Escape and gives the focus back to the button', async () => {
    fakeBoardApi()
    const user = userEvent.setup()
    await renderBoard()

    await user.click(screen.getByRole('button', { name: 'Add list' }))
    await user.keyboard('{Escape}')

    expect(screen.queryByLabelText('List title')).toBeNull()
    expect(document.activeElement).toBe(
      screen.getByRole('button', { name: 'Add list' }),
    )
  })
})

describe('renaming a list', () => {
  it('does not drag the list while selecting text in the dialog', async () => {
    fakeBoardApi({ permissions: EDITOR, titles: ['To do'] })
    const user = userEvent.setup()
    await renderBoard()

    await chooseInMenu(user, 'To do', 'Rename')
    const field = screen.getByLabelText('Title')
    fireEvent.mouseDown(field, { button: 0, clientX: 0, clientY: 0 })
    fireEvent.mouseMove(document, { clientX: 20, clientY: 0 })

    // A drag would show a copy of the list, with a second heading.
    expect(screen.getAllByText('To do', { selector: 'h2' })).toHaveLength(1)
    fireEvent.mouseUp(document)
  })

  it('starts with the old title and shows the new one', async () => {
    fakeBoardApi({ titles: ['To do', 'Done'] })
    const user = userEvent.setup()
    await renderBoard()

    const dialog = await chooseInMenu(user, 'To do', 'Rename')
    const field = within(dialog).getByLabelText<HTMLInputElement>('Title')
    expect(field.value).toBe('To do')
    await user.clear(field)
    await user.type(field, 'Doing{Enter}')

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(shownLists()).toEqual(['Doing', 'Done'])
    expect(await screen.findByText('List renamed.')).toBeTruthy()
    expect(document.activeElement).toBe(
      screen.getByRole('button', { name: 'Actions for Doing' }),
    )
  })

  it('shows an error from the API in the dialog', async () => {
    fakeBoardApi({ titles: ['To do'] })
    refuseNext('patch', 'List not found.')
    const user = userEvent.setup()
    await renderBoard()

    const dialog = await chooseInMenu(user, 'To do', 'Rename')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(await within(dialog).findByText('List not found.')).toBeTruthy()
  })
})

describe('deleting a list', () => {
  it('says how many cards go with it, then deletes it', async () => {
    fakeBoardApi({
      titles: ['To do', 'Done'],
      cards: [
        ['Write', 'To do'],
        ['Test', 'To do'],
        ['Plan', 'Done'],
      ],
    })
    const user = userEvent.setup()
    await renderBoard()

    const dialog = await chooseInMenu(user, 'To do', 'Delete')
    expect(dialog.textContent).toContain('Its 2 cards will be deleted too.')
    await user.click(
      within(dialog).getByRole('button', { name: 'Delete list' }),
    )

    expect(await screen.findByText('List deleted.')).toBeTruthy()
    expect(shownLists()).toEqual(['Done'])
    expect(screen.queryByText('Write')).toBeNull()
    expect(screen.getByText('Plan')).toBeTruthy()
  })

  it('deletes nothing when the user cancels', async () => {
    fakeBoardApi({ titles: ['To do'] })
    const user = userEvent.setup()
    await renderBoard()

    const dialog = await chooseInMenu(user, 'To do', 'Delete')
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(shownLists()).toEqual(['To do'])
  })

  it('shows an error from the API in the dialog', async () => {
    fakeBoardApi({ titles: ['To do'] })
    refuseNext('delete', 'You do not have permission to do this.')
    const user = userEvent.setup()
    await renderBoard()

    const dialog = await chooseInMenu(user, 'To do', 'Delete')
    await user.click(
      within(dialog).getByRole('button', { name: 'Delete list' }),
    )

    expect(
      await within(dialog).findByText('You do not have permission to do this.'),
    ).toBeTruthy()
  })
})
