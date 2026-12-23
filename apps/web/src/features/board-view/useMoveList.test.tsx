// @vitest-environment jsdom
// Saving a new order of the lists: the screen first, then the API (FR-LST-04).
//
// As in useMoveCard.test.tsx, a button makes the move that a drop would make.
import { fireEvent, screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it } from 'vitest'

import { startSession } from '@/lib/session-store'
import { answerBoardView } from '@/test/board-view'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import type { BoardList } from './board-view-api'
import { moveList, type ListMove } from './move-list'
import { useBoardView } from './useBoardView'
import { useMoveList } from './useMoveList'

startFakeApi()

const BOARD_ID = 'board'
const LISTS_URL = `/api/v1/boards/${BOARD_ID}/lists`
const NOW = '2026-12-20T09:00:00Z'

function list(id: string): BoardList {
  return {
    id,
    board_id: BOARD_ID,
    title: id,
    created_at: NOW,
    updated_at: NOW,
  }
}

// What the fake API has saved, and the moves it received.
let saved: BoardList[]
let requests: unknown[]
// The API answers a move only when the test calls the next one of these.
let answers: (() => void)[]

function fakeApi({ refuseWith }: { refuseWith?: number } = {}) {
  server.use(
    answerBoardView(`/api/v1/boards/${BOARD_ID}`, () => ({
      board: {},
      lists: saved,
    })),
    http.post(`${LISTS_URL}/:listId/move`, async ({ request, params }) => {
      const body = (await request.json()) as { after_list_id: string | null }
      requests.push(body)
      await new Promise<void>((resolve) => answers.push(resolve))
      if (refuseWith) {
        return HttpResponse.json(
          {
            error: {
              code: 'refused',
              message: 'No.',
              details: null,
              request_id: 'r1',
            },
          },
          { status: refuseWith },
        )
      }
      const listId = String(params.listId)
      saved = moveList(saved, { listId, afterListId: body.after_list_id })
      return HttpResponse.json(saved.find((item) => item.id === listId))
    }),
  )
}

function TestBoard({ moves }: { moves: ListMove[] }) {
  const { data } = useBoardView(BOARD_ID)
  const { lists, move } = useMoveList(BOARD_ID, data?.lists ?? [])
  return (
    <>
      <p data-testid="lists">{lists.map((item) => item.id).join('')}</p>
      {moves.map((item, index) => (
        <button key={index} onClick={() => move(item)}>
          Move {index + 1}
        </button>
      ))}
    </>
  )
}

const shownLists = () => screen.getByTestId('lists').textContent
const press = (name: string) =>
  fireEvent.click(screen.getByRole('button', { name }))

async function renderBoard(...moves: ListMove[]) {
  renderWithQuery(<TestBoard moves={moves} />)
  await waitFor(() => expect(shownLists()).toBe('ABC'))
}

const C_FIRST: ListMove = { listId: 'C', afterListId: null }
const A_LAST: ListMove = { listId: 'A', afterListId: 'B' }

beforeEach(() => {
  resetSession()
  startSession('token-123')
  saved = ['A', 'B', 'C'].map(list)
  requests = []
  answers = []
})

describe('useMoveList', () => {
  it('keeps a saved move when the board cannot be loaded again', async () => {
    fakeApi()
    await renderBoard(C_FIRST)
    server.use(
      http.get(`/api/v1/boards/${BOARD_ID}/view`, () => HttpResponse.error()),
    )

    press('Move 1')
    await waitFor(() => expect(answers).toHaveLength(1))
    answers[0]()

    await screen.findByText('List moved.')
    expect(shownLists()).toBe('CAB')
  })

  it('moves the list on screen before the API has answered', async () => {
    fakeApi()
    await renderBoard(C_FIRST)

    press('Move 1')

    // At once: no waiting here.
    expect(shownLists()).toBe('CAB')
    await waitFor(() => expect(answers).toHaveLength(1))
    expect(requests).toEqual([{ after_list_id: null }])

    answers[0]()
    await waitFor(() =>
      expect(saved.map((item) => item.id).join('')).toBe('CAB'),
    )
    expect(shownLists()).toBe('CAB')
    expect(await screen.findByText('List moved.')).toBeTruthy()
  })

  it.each([
    [403, 'We could not move the list. No.'],
    [
      409,
      'Someone else just changed the lists, so the list was not moved. Please try again.',
    ],
  ])(
    'puts the list back and says why when the API answers %i',
    async (status, message) => {
      fakeApi({ refuseWith: status })
      await renderBoard(C_FIRST)

      press('Move 1')
      expect(shownLists()).toBe('CAB')
      await waitFor(() => expect(answers).toHaveLength(1))
      answers[0]()

      expect(await screen.findByText(message)).toBeTruthy()
      expect(shownLists()).toBe('ABC')
    },
  )

  it('sends quick moves one at a time, in order', async () => {
    fakeApi()
    await renderBoard(C_FIRST, A_LAST)

    press('Move 1')
    press('Move 2')

    // The screen already shows both, and only the first one has been sent.
    expect(shownLists()).toBe('CBA')
    await waitFor(() => expect(answers).toHaveLength(1))
    expect(requests).toHaveLength(1)

    answers[0]()
    await waitFor(() => expect(answers).toHaveLength(2))
    expect(shownLists()).toBe('CBA')

    answers[1]()
    await waitFor(() =>
      expect(saved.map((item) => item.id).join('')).toBe('CBA'),
    )
    expect(shownLists()).toBe('CBA')
  })
})
