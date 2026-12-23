// @vitest-environment jsdom
// Saving a move: the screen first, then the API (FR-RT-01, FR-RT-02).
//
// jsdom has no layout, so a real drag cannot be tested here. A button makes the move that a
// drop would make; what a drop means is tested in move-card.test.ts.
import { fireEvent, screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it } from 'vitest'

import { startSession } from '@/lib/session-store'
import { answerBoardView } from '@/test/board-view'
import { renderWithQuery } from '@/test/render'
import { server, startFakeApi } from '@/test/server'
import { resetSession } from '@/test/session'

import type { BoardCard } from './board-view-api'
import { moveCard, type CardMove } from './move-card'
import { useBoardView } from './useBoardView'
import { useMoveCard } from './useMoveCard'

startFakeApi()

const BOARD_ID = 'board'
const CARDS_URL = `/api/v1/boards/${BOARD_ID}/cards`
const NOW = '2026-12-20T09:00:00Z'

function card(id: string, listId: string): BoardCard {
  return {
    id,
    list_id: listId,
    board_id: BOARD_ID,
    title: id,
    description: null,
    due_date: null,
    version: 1,
    assignees: [],
    created_at: NOW,
    updated_at: NOW,
  }
}

type MoveBody = {
  version: number
  list_id: string
  after_card_id: string | null
}

// What the fake API has saved, and the moves it received.
let saved: BoardCard[]
let requests: MoveBody[]
// The API answers a move only when the test calls the next one of these.
let answers: (() => void)[]

const refusal = (status: number, code: string) =>
  HttpResponse.json(
    { error: { code, message: 'No.', details: null, request_id: 'r1' } },
    { status },
  )

function fakeApi({ refuseWith }: { refuseWith?: () => Response } = {}) {
  server.use(
    answerBoardView(`/api/v1/boards/${BOARD_ID}`, () => ({
      board: {},
      cards: saved,
      lists: [{ id: 'todo' }, { id: 'done' }],
    })),
    http.post(`${CARDS_URL}/:cardId/move`, async ({ request, params }) => {
      const body = (await request.json()) as MoveBody
      requests.push(body)
      await new Promise<void>((resolve) => answers.push(resolve))
      if (refuseWith) return refuseWith()

      const current = saved.find((item) => item.id === params.cardId)
      if (!current || current.version !== body.version) {
        return refusal(409, 'conflict')
      }
      const updated = {
        ...current,
        list_id: body.list_id,
        version: current.version + 1,
      }
      saved = moveCard(saved, {
        cardId: current.id,
        listId: body.list_id,
        afterCardId: body.after_card_id,
      }).map((item) => (item.id === updated.id ? updated : item))
      return HttpResponse.json(updated)
    }),
  )
}

// Shows the cards as "A:todo B:todo ...", with a button for each move.
function TestBoard({ moves }: { moves: CardMove[] }) {
  const { data } = useBoardView(BOARD_ID)
  const { cards, move } = useMoveCard(BOARD_ID, data?.cards ?? [])
  return (
    <>
      <p data-testid="cards">
        {cards.map((item) => `${item.id}:${item.list_id}`).join(' ')}
      </p>
      <p data-testid="lists">{data?.lists.map(({ id }) => id).join(' ')}</p>
      {moves.map((item, index) => (
        <button key={index} onClick={() => move(item)}>
          Move {index + 1}
        </button>
      ))}
    </>
  )
}

const shownCards = () => screen.getByTestId('cards').textContent
const press = (name: string) =>
  fireEvent.click(screen.getByRole('button', { name }))

async function renderBoard(...moves: CardMove[]) {
  renderWithQuery(<TestBoard moves={moves} />)
  await waitFor(() => expect(shownCards()).toBe('A:todo B:todo X:done'))
}

const B_AFTER_X: CardMove = { cardId: 'B', listId: 'done', afterCardId: 'X' }
const B_FIRST: CardMove = { cardId: 'B', listId: 'todo', afterCardId: null }

beforeEach(() => {
  resetSession()
  startSession('token-123')
  saved = [card('A', 'todo'), card('B', 'todo'), card('X', 'done')]
  requests = []
  answers = []
})

describe('useMoveCard', () => {
  it('keeps a saved move when the board cannot be loaded again', async () => {
    fakeApi()
    await renderBoard(B_AFTER_X, B_FIRST)
    let failedLoads = 0
    server.use(
      http.get(`/api/v1/boards/${BOARD_ID}/view`, () => {
        failedLoads += 1
        return HttpResponse.error()
      }),
    )

    press('Move 1')
    await waitFor(() => expect(answers).toHaveLength(1))
    answers[0]()
    await screen.findByText('Card moved.')
    expect(failedLoads).toBe(1)
    expect(shownCards()).toBe('A:todo X:done B:done')

    // The next move already has the new version, and the lists are still there too.
    press('Move 2')
    await waitFor(() => expect(requests).toHaveLength(2))
    expect(requests.map((request) => request.version)).toEqual([1, 2])
    expect(screen.getByTestId('lists').textContent).toBe('todo done')
  })

  it('moves the card on screen before the API has answered', async () => {
    fakeApi()
    await renderBoard(B_AFTER_X)

    press('Move 1')

    // At once: no waiting here.
    expect(shownCards()).toBe('A:todo X:done B:done')
    await waitFor(() => expect(answers).toHaveLength(1))
    expect(requests).toEqual([
      { version: 1, list_id: 'done', after_card_id: 'X' },
    ])

    answers[0]()
    await waitFor(() =>
      expect(saved.map((item) => item.id)).toEqual([...'AXB']),
    )
    expect(shownCards()).toBe('A:todo X:done B:done')
  })

  it('puts the card back and says why when the API refuses', async () => {
    fakeApi({ refuseWith: () => refusal(403, 'forbidden') })
    await renderBoard(B_AFTER_X)

    press('Move 1')
    expect(shownCards()).toBe('A:todo X:done B:done')
    await waitFor(() => expect(answers).toHaveLength(1))
    answers[0]()

    expect(
      await screen.findByText('We could not move the card. No.'),
    ).toBeTruthy()
    expect(shownCards()).toBe('A:todo B:todo X:done')
  })

  it('after a 409, shows what the other person changed', async () => {
    fakeApi()
    await renderBoard(B_AFTER_X)
    // Somebody moved B to the top a moment ago. This page does not know yet.
    saved = [{ ...card('B', 'todo'), version: 2 }, saved[0], saved[2]]

    press('Move 1')
    await waitFor(() => expect(answers).toHaveLength(1))
    answers[0]()

    expect(
      await screen.findByText('Someone else just changed this card', {
        exact: false,
      }),
    ).toBeTruthy()
    await waitFor(() => expect(shownCards()).toBe('B:todo A:todo X:done'))
  })

  it('sends a second move of the same card after the first, with the new version', async () => {
    fakeApi()
    await renderBoard(B_AFTER_X, B_FIRST)

    press('Move 1')
    press('Move 2')

    // The screen already shows the last place, and only the first move has been sent.
    expect(shownCards()).toBe('B:todo A:todo X:done')
    await waitFor(() => expect(answers).toHaveLength(1))
    expect(requests).toHaveLength(1)

    answers[0]()
    await waitFor(() => expect(answers).toHaveLength(2))
    expect(shownCards()).toBe('B:todo A:todo X:done')
    expect(requests[1]).toEqual({
      version: 2,
      list_id: 'todo',
      after_card_id: null,
    })

    answers[1]()
    await waitFor(() =>
      expect(saved.map((item) => item.version)).toEqual([3, 1, 1]),
    )
    expect(shownCards()).toBe('B:todo A:todo X:done')
  })
})
