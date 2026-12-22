// What is inside the "Delete list?" dialog (FR-LST-03). The API deletes at once, so this is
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

import { deleteList, type BoardList } from './board-view-api'
import { boardKeys } from './useBoardView'

function cardsWarning(cardCount: number) {
  if (cardCount === 0) return 'It has no cards.'
  if (cardCount === 1) return 'Its 1 card will be deleted too.'
  return `Its ${cardCount} cards will be deleted too.`
}

export function DeleteListContent({
  list,
  cardCount,
  onDeleted,
}: {
  list: BoardList
  cardCount: number
  onDeleted: () => void
}) {
  const queryClient = useQueryClient()

  const deleteMutation = useMutation({
    mutationFn: () => deleteList(list.board_id, list.id),
    onSuccess: async () => {
      // The cards went with the list, so both are loaded again.
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: boardKeys.lists(list.board_id),
        }),
        queryClient.invalidateQueries({
          queryKey: boardKeys.cards(list.board_id),
        }),
      ])
      onDeleted()
      notifySuccess('List deleted.')
    },
  })

  return (
    <>
      <DialogHeader>
        <DialogTitle>Delete list?</DialogTitle>
        <DialogDescription className="wrap-anywhere">
          "{list.title}" will be deleted for everyone. {cardsWarning(cardCount)}{' '}
          This cannot be undone.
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
          onClick={() => deleteMutation.mutate()}
          disabled={deleteMutation.isPending}
        >
          {deleteMutation.isPending ? 'Deleting...' : 'Delete list'}
        </Button>
      </DialogFooter>
    </>
  )
}
