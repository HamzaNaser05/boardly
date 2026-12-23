import { useQuery } from '@tanstack/react-query'

import { getBoardView } from './board-view-api'

// Where the data of a board is kept in the TanStack Query cache.
export const boardKeys = {
  // The start of all the keys below: everything we hold about this board.
  all: (boardId: string) => ['board', boardId] as const,
  // The board with its lists, cards and members. After any change to one of them, all of it is
  // loaded again: it is one call, and usually the API has the answer ready in Redis (ADR 0016).
  view: (boardId: string) => ['board', boardId, 'view'] as const,
  // Loaded by the card window only, when it opens.
  comments: (boardId: string, cardId: string) =>
    ['board', boardId, 'comments', cardId] as const,
  // Loaded by the Share window only, when it opens.
  invitations: (boardId: string) => ['board', boardId, 'invitations'] as const,
}

// The name of the actions after which this user cannot see the board any more: deleting or
// leaving it. The live updates use it to see that it was this page that did it, and not someone
// else.
export const leavePageKey = (boardId: string) => ['leave-page', boardId]

// Everything the board page needs, in one call (NFR-PERF-04).
export function useBoardView(boardId: string) {
  return useQuery({
    queryKey: boardKeys.view(boardId),
    queryFn: ({ signal }) => getBoardView(boardId, signal),
  })
}
