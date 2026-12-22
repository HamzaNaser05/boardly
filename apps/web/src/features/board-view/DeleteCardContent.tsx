// What is inside the "Delete card?" dialog (FR-CRD-07). The API deletes at once, so this is
// the "are you sure?" step.
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  DialogClose,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { notifySuccess } from '@/lib/notify'

import { deleteCard, type BoardCard } from './board-view-api'
import { boardKeys } from './useBoardView'

export function DeleteCardContent({
  card,
  onDeleted,
}: {
  card: BoardCard
  onDeleted: () => void
}) {
  const queryClient = useQueryClient()

  const deleteMutation = useMutation({
    mutationFn: () => deleteCard(card.board_id, card.id),
    onSuccess: () => {
      // Not awaited: the card window closes right away, before the card is gone from the
      // board. Otherwise it would show "Card not found" for a moment.
      void queryClient.invalidateQueries({
        queryKey: boardKeys.cards(card.board_id),
      })
      notifySuccess('Card deleted.')
    },
  })

  return (
    <>
      <DialogHeader>
        <DialogTitle>Delete card?</DialogTitle>
        <DialogDescription className="wrap-anywhere">
          "{card.title}" will be deleted for everyone. This cannot be undone.
        </DialogDescription>
      </DialogHeader>
      {deleteMutation.isError && (
        <Alert variant="destructive">
          <AlertDescription>
            {authErrorMessage(deleteMutation.error)}
          </AlertDescription>
        </Alert>
      )}
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancel</Button>
        </DialogClose>
        <Button
          variant="destructive"
          // Given to mutate() and not to useMutation() on purpose: then it does not run if the
          // user closed this dialog while waiting. Closing the window twice would leave the
          // board.
          onClick={() =>
            deleteMutation.mutate(undefined, { onSuccess: onDeleted })
          }
          disabled={deleteMutation.isPending}
        >
          {deleteMutation.isPending ? 'Deleting...' : 'Delete card'}
        </Button>
      </DialogFooter>
    </>
  )
}
