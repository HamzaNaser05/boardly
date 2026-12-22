// What is inside the "Delete board?" dialog (FR-BRD-04). The API deletes at once, so this is
// the "are you sure?" step.
import { useMutation } from '@tanstack/react-query'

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

import { deleteBoard, type Board } from './board-view-api'
import { leavePageKey } from './useBoardView'
import { useLeavePage } from './useLeavePage'

export function DeleteBoardContent({ board }: { board: Board }) {
  const leavePage = useLeavePage(board.id)

  const deleteMutation = useMutation({
    mutationKey: leavePageKey(board.id),
    mutationFn: () => deleteBoard(board.id),
    onSuccess: async () => {
      await leavePage()
      notifySuccess('Board deleted.')
    },
  })

  return (
    <>
      <DialogHeader>
        <DialogTitle>Delete board?</DialogTitle>
        <DialogDescription className="wrap-anywhere">
          "{board.title}" will be deleted for everyone, with all its lists and
          cards. This cannot be undone.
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
          {deleteMutation.isPending ? 'Deleting...' : 'Delete board'}
        </Button>
      </DialogFooter>
    </>
  )
}
