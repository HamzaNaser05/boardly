// Saves an edit of a card, and notices when someone else saved the same card first (FR-CRD-08).
//
// Every card has a version that goes up by 1 with each edit. We send the version the user saw.
// If the card has a newer one by then, the API saves nothing and answers 409.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { ApiError } from '@/lib/api-client'

import { updateCard, type BoardCard, type CardChanges } from './board-view-api'
import { boardKeys } from './useBoardView'

const HTTP_CONFLICT = 409

function isConflictError(error: unknown) {
  return error instanceof ApiError && error.status === HTTP_CONFLICT
}

// Call it in the edit form: `card` is always the newest one we have, and the form opens when
// the user starts editing.
export function useCardEdit(
  card: BoardCard,
  onSaved: (changes: CardChanges) => void,
) {
  const queryClient = useQueryClient()
  // The version when the user started editing. It stays the same on purpose: the page can load
  // a newer card in the background, and saving with that version would replace a change the
  // user never saw.
  const [startVersion] = useState(card.version)

  const reloadCards = () =>
    queryClient.invalidateQueries({ queryKey: boardKeys.cards(card.board_id) })

  const mutation = useMutation({
    mutationFn: (data: CardChanges & { version: number }) =>
      updateCard(card.board_id, card.id, data),
    onSuccess: async (_, changes) => {
      await reloadCards()
      onSaved(changes)
    },
    // Load the other person's change, so the form can show it.
    onError: async (error) => {
      if (isConflictError(error)) await reloadCards()
    },
  })

  // True once the newer card has arrived and is on the screen.
  const hasConflict =
    isConflictError(mutation.error) && card.version !== startVersion

  return {
    save: (changes: CardChanges) =>
      mutation.mutate({
        ...changes,
        // After a conflict the user has seen the newest card, so saving again is a choice.
        version: hasConflict ? card.version : startVersion,
      }),
    isSaving: mutation.isPending,
    hasConflict,
    // Any other reason the save failed, or null.
    error: hasConflict ? null : mutation.error,
  }
}
