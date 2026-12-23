// @vitest-environment jsdom
// Editing and deleting a board from its page (FR-BRD-03, FR-BRD-04).
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import type { PermissionKey } from './board-view-api'
import { BoardPage } from './BoardPage'

startFakeApi()

const BOARD_ID = '11111111-1111-4111-8111-111111111111'
const BOARD_URL = `/api/v1/boards/${BOARD_ID}`
const NOW = '2026-12-20T09:00:00Z'

const VIEWER: PermissionKey[] = ['board.view']
const ADMIN: PermissionKey[] = [...VIEWER, 'board.update']
const OWNER: PermissionKey[] = [...ADMIN, 'board.delete']

function apiError(status: number, code: string, message: string) {
  return HttpResponse.json(
    { error: { code, message, details: null, request_id: 'r1' } },
    { status },
  )
}

// A fake API that holds one board, like the real one. After a delete it answers 404.
function fakeBoardApi(permissions: PermissionKey[] = OWNER) {
  const patchBodies: unknown[] = []
  let board: Record<string, unknown> | null = {
    id: BOARD_ID,
    owner_id: 'owner',
    title: 'Roadmap',
    description: 'Plans for the year',
    created_at: NOW,
    updated_at: NOW,
  }
  const orNotFound = (answer: object) =>
    board
      ? HttpResponse.json(answer)
      : apiError(404, 'not_found', 'Board not found.')

  server.use(
    http.get('/api/v1/users/me/settings', () =>
      HttpResponse.json({
        theme: 'system',
        time_zone: 'UTC',
        date_format: 'DD/MM/YYYY',
        dashboard_sort: 'last_activity',
      }),
    ),
    http.get(`${BOARD_URL}/view`, () =>
      orNotFound({
        board: { ...board, permissions },
        lists: [],
        cards: [],
        members: [],
      }),
    ),
    http.patch(BOARD_URL, async ({ request }) => {
      const body = (await request.json()) as {
        title: string
        description: string
      }
      patchBodies.push(body)
      board = { ...board, ...body, description: body.description || null }
      return HttpResponse.json(board)
    }),
    http.delete(BOARD_URL, () => {
      board = null
      return new HttpResponse(null, { status: 204 })
    }),
  )
  return patchBodies
}

// Stands in for the dashboard, with a button that works like the browser's Back button.
function FakeDashboard() {
  const navigate = useNavigate()
  return <button onClick={() => void navigate(-1)}>Dashboard: go back</button>
}

async function renderBoard() {
  renderWithQuery(
    <MemoryRouter initialEntries={[`/boards/${BOARD_ID}`]}>
      <Routes>
        <Route path="/boards" element={<FakeDashboard />} />
        <Route path="/boards/:boardId" element={<BoardPage />} />
      </Routes>
    </MemoryRouter>,
  )
  await screen.findByRole('heading', { level: 1, name: 'Roadmap' })
}

async function chooseInMenu(
  user: ReturnType<typeof userEvent.setup>,
  action: 'Edit board' | 'Delete board',
) {
  await user.click(screen.getByRole('button', { name: 'Board actions' }))
  await user.click(await screen.findByRole('menuitem', { name: action }))
  return screen.findByRole('dialog')
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
})

describe('which actions are shown', () => {
  it('shows no menu to a user who can only view', async () => {
    fakeBoardApi(VIEWER)
    await renderBoard()

    expect(screen.queryByRole('button', { name: 'Board actions' })).toBeNull()
  })

  it.each([
    ['an Admin edit only', ADMIN, ['Edit board']],
    ['an Owner edit and delete', OWNER, ['Edit board', 'Delete board']],
  ])('lets %s', async (_, permissions, expected) => {
    fakeBoardApi(permissions)
    const user = userEvent.setup()
    await renderBoard()

    await user.click(screen.getByRole('button', { name: 'Board actions' }))
    const items = await screen.findAllByRole('menuitem')
    expect(items.map((item) => item.textContent)).toEqual(expected)
  })
})

describe('editing the board', () => {
  it('starts with the saved values and shows the new ones', async () => {
    const patchBodies = fakeBoardApi()
    const user = userEvent.setup()
    await renderBoard()

    const dialog = await chooseInMenu(user, 'Edit board')
    const title = within(dialog).getByLabelText<HTMLInputElement>('Title')
    const description = within(dialog).getByLabelText<HTMLTextAreaElement>(
      'Description (optional)',
    )
    expect(title.value).toBe('Roadmap')
    expect(description.value).toBe('Plans for the year')
    await user.clear(title)
    await user.type(title, 'Roadmap 2027')
    await user.clear(description)
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Board saved.')).toBeTruthy()
    expect(
      screen.getByRole('heading', { level: 1, name: 'Roadmap 2027' }),
    ).toBeTruthy()
    expect(screen.queryByText('Plans for the year')).toBeNull()
    expect(patchBodies).toEqual([{ title: 'Roadmap 2027', description: '' }])
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(document.activeElement).toBe(
      screen.getByRole('button', { name: 'Board actions' }),
    )
  })

  it('checks the title before sending it', async () => {
    const patchBodies = fakeBoardApi()
    const user = userEvent.setup()
    await renderBoard()

    const dialog = await chooseInMenu(user, 'Edit board')
    await user.clear(within(dialog).getByLabelText('Title'))
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(await within(dialog).findByText('Enter a title.')).toBeTruthy()
    expect(patchBodies).toEqual([])
  })

  it('shows an error from the API in the dialog', async () => {
    fakeBoardApi()
    server.use(
      http.patch(BOARD_URL, () => apiError(403, 'forbidden', 'Not allowed.')),
    )
    const user = userEvent.setup()
    await renderBoard()

    const dialog = await chooseInMenu(user, 'Edit board')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(await within(dialog).findByText('Not allowed.')).toBeTruthy()
  })
})

describe('deleting the board', () => {
  it('goes to the dashboard, and going back does not show the old board', async () => {
    fakeBoardApi()
    const user = userEvent.setup()
    await renderBoard()

    const dialog = await chooseInMenu(user, 'Delete board')
    expect(dialog.textContent).toContain('"Roadmap" will be deleted')
    await user.click(
      within(dialog).getByRole('button', { name: 'Delete board' }),
    )

    const back = await screen.findByRole('button', {
      name: 'Dashboard: go back',
    })
    expect(await screen.findByText('Board deleted.')).toBeTruthy()
    await user.click(back)
    expect(await screen.findByText('Board not found')).toBeTruthy()
  })

  it('deletes nothing when the user cancels', async () => {
    fakeBoardApi()
    const user = userEvent.setup()
    await renderBoard()

    const dialog = await chooseInMenu(user, 'Delete board')
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(screen.getByRole('heading', { name: 'Roadmap' })).toBeTruthy()
  })

  it('stays on the board and shows the error when the API refuses', async () => {
    fakeBoardApi()
    server.use(
      http.delete(BOARD_URL, () => apiError(403, 'forbidden', 'Not allowed.')),
    )
    const user = userEvent.setup()
    await renderBoard()

    const dialog = await chooseInMenu(user, 'Delete board')
    await user.click(
      within(dialog).getByRole('button', { name: 'Delete board' }),
    )

    expect(await within(dialog).findByText('Not allowed.')).toBeTruthy()
  })
})
