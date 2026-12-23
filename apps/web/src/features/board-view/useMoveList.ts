// Moves a list: the screen changes at once, and the API saves it in the background (FR-LST-04).
//
// It works like useMoveCard.ts: the moves that are not saved yet are shown on top of the saved
// lists. It is simpler, because a list has no version.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { ApiError } from '@/lib/api-client'
import { notifyError, notifySuccess } from '@/lib/notify'

import { saveListMove, type BoardList, type BoardView } from './board-view-api'
import { moveList, type ListMove } from './move-list'
import { boardKeys } from './useBoardView'

const HTTP_CONFLICT = 409

function errorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === HTTP_CONFLICT) {
    return 'Someone else just changed the lists, so the list was not moved. Please try again.'
  }
  const reason = error instanceof ApiError ? ` ${error.message}` : ''
  return `We could not move the list.${reason}`
}

export function useMoveList(boardId: string, savedLists: BoardList[]) {
  const queryClient = useQueryClient()
  const viewKey = boardKeys.view(boardId)
  const [unsavedMoves, setUnsavedMoves] = useState<ListMove[]>([])

  const forget = (move: ListMove) =>
    setUnsavedMoves((moves) => moves.filter((item) => item !== move))

  const mutation = useMutation({
    // One at a time, in order: the last move the user made must also be the last one saved.
    scope: { id: `move-list-${boardId}` },
    mutationFn: (move: ListMove) =>
      saveListMove(boardId, move.listId, { after_list_id: move.afterListId }),
    onSuccess: async (_, move) => {
      // Now the move is real: put it in the saved lists.
      queryClient.setQueryData<BoardView>(
        viewKey,
        (view) => view && { ...view, lists: moveList(view.lists, move) },
      )
      await queryClient.invalidateQueries({ queryKey: viewKey })
      forget(move)
      notifySuccess('List moved.')
    },
    onError: async (error, move) => {
      forget(move)
      notifyError(errorMessage(error))
      // Show what the others changed.
      await queryClient.invalidateQueries({ queryKey: viewKey })
    },
  })

  return {
    // The lists as the user should see them.
    lists: unsavedMoves.reduce(moveList, savedLists),
    move: (move: ListMove) => {
      setUnsavedMoves((moves) => [...moves, move])
      mutation.mutate(move)
    },
  }
}
