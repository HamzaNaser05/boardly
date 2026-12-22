// What is inside the "Delete board?" dialog (FR-BRD-04). The API deletes at once, so this is
// the "are you sure?" step.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'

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
import { MY_BOARDS_KEY } from '@/features/boards/useMyBoards'
import { notifySuccess } from '@/lib/notify'

import { deleteBoard, type Board } from './board-view-api'
import { boardKeys, deleteBoardKey } from './useBoardView'

export function DeleteBoardContent({ board }: { board: Board }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const deleteMutation = useMutation({
    mutationKey: deleteBoardKey(board.id),
    mutationFn: () => deleteBoard(board.id),
    onSuccess: async () => {
      void queryClient.invalidateQueries({ queryKey: MY_BOARDS_KEY })
      // Leave the page first, then forget the board. The other way round, the open page
      // would ask the API for a board that is gone.
      await navigate('/boards')
      queryClient.removeQueries({ queryKey: boardKeys.all(board.id) })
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
