import { useQuery } from '@tanstack/react-query'

import { getBoard, getCards, getLists, getMembers } from './board-view-api'

// Where each part of a board is kept in the TanStack Query cache.
export const boardKeys = {
  // The start of all the keys below: everything we hold about this board.
  all: (boardId: string) => ['board', boardId] as const,
  board: (boardId: string) => ['board', boardId, 'details'] as const,
  lists: (boardId: string) => ['board', boardId, 'lists'] as const,
  cards: (boardId: string) => ['board', boardId, 'cards'] as const,
  members: (boardId: string) => ['board', boardId, 'members'] as const,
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

// Everything the board page needs. The four calls run at the same time. They are kept apart
// so that later a change to one card does not load the whole board again.
export function useBoardView(boardId: string) {
  const board = useQuery({
    queryKey: boardKeys.board(boardId),
    queryFn: ({ signal }) => getBoard(boardId, signal),
  })
  const lists = useQuery({
    queryKey: boardKeys.lists(boardId),
    queryFn: ({ signal }) => getLists(boardId, signal),
  })
  const cards = useQuery({
    queryKey: boardKeys.cards(boardId),
    queryFn: ({ signal }) => getCards(boardId, signal),
  })
  const members = useQuery({
    queryKey: boardKeys.members(boardId),
    queryFn: ({ signal }) => getMembers(boardId, signal),
  })

  const queries = [board, lists, cards, members]
  // Only the calls that never gave an answer. If loading again fails later, the last answer
  // is still there and the page keeps showing it.
  const failed = queries.filter((query) => query.isError && !query.data)

  return {
    board: board.data,
    lists: lists.data,
    cards: cards.data,
    members: members.data,
    error: failed[0]?.error ?? null,
    isFetching: queries.some((query) => query.isFetching),
    retry: () => failed.forEach((query) => void query.refetch()),
  }
}
