// The fake answer of the call that loads a whole board, for the page tests.
import { http, HttpResponse } from 'msw'

type FakeView = {
  board: object
  lists?: object[]
  cards?: object[]
  members?: object[]
}

// `view` is called for every request, so a test can change the board in between.
export function answerBoardView(boardUrl: string, view: () => FakeView) {
  return http.get(`${boardUrl}/view`, () =>
    HttpResponse.json({ lists: [], cards: [], members: [], ...view() }),
  )
}
