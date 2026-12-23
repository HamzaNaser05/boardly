// Moves a card: the screen changes at once, and the API saves it in the background (FR-RT-01,
// FR-RT-02).
//
// We do not change the saved cards before the API agrees. We keep a list of the moves that are
// not saved yet, and show them on top of the saved cards. If the API refuses a move, we drop it
// from the list, and the card is back in its old place by itself.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { ApiError } from '@/lib/api-client'
import { notifyError, notifySuccess } from '@/lib/notify'

import { saveCardMove, type BoardCard, type BoardView } from './board-view-api'
import { moveCard, type CardMove } from './move-card'
import { boardKeys } from './useBoardView'

const HTTP_CONFLICT = 409

function errorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === HTTP_CONFLICT) {
    return 'Someone else just changed this card or its list, so it was not moved. Please try again.'
  }
  const reason = error instanceof ApiError ? ` ${error.message}` : ''
  return `We could not move the card.${reason}`
}

export function useMoveCard(boardId: string, savedCards: BoardCard[]) {
  const queryClient = useQueryClient()
  const viewKey = boardKeys.view(boardId)
  const [unsavedMoves, setUnsavedMoves] = useState<CardMove[]>([])

  const forget = (move: CardMove) =>
    setUnsavedMoves((moves) => moves.filter((item) => item !== move))

  const mutation = useMutation({
    // Moves with the same scope are sent one at a time, in order. So a second move of the same
    // card waits for the first one, and can send the version that the first one got.
    scope: { id: `move-card-${boardId}` },
    mutationFn: (move: CardMove) => {
      // Read the version now, not when the card was dropped: a move before this one changed it.
      const card = queryClient
        .getQueryData<BoardView>(viewKey)
        ?.cards.find((item) => item.id === move.cardId)
      if (!card) throw new Error('The card is no longer on the board.')
      return saveCardMove(boardId, move.cardId, {
        version: card.version,
        list_id: move.listId,
        after_card_id: move.afterCardId,
      })
    },
    onSuccess: async (savedCard, move) => {
      // Now the move is real: put it in the saved cards, with the new version.
      queryClient.setQueryData<BoardView>(
        viewKey,
        (view) =>
          view && {
            ...view,
            cards: moveCard(view.cards, move).map((card) =>
              card.id === savedCard.id ? savedCard : card,
            ),
          },
      )
      await queryClient.invalidateQueries({ queryKey: viewKey })
      forget(move)
      notifySuccess('Card moved.')
    },
    onError: async (error, move) => {
      forget(move)
      notifyError(errorMessage(error))
      // Show what the others changed.
      await queryClient.invalidateQueries({ queryKey: viewKey })
    },
  })

  return {
    // The cards as the user should see them.
    cards: unsavedMoves.reduce(moveCard, savedCards),
    // True until the move is saved. The card gets a new version then, so it must not be edited
    // before that.
    isMoving: (cardId: string) =>
      unsavedMoves.some((move) => move.cardId === cardId),
    move: (move: CardMove) => {
      setUnsavedMoves((moves) => [...moves, move])
      mutation.mutate(move)
    },
  }
}
