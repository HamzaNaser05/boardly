// The "Leave board" button of the members window, with its confirmation (FR-COL-10).
import { useMutation } from '@tanstack/react-query'
import { LogOutIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogTrigger } from '@/components/ui/dialog'
import type { Board } from '@/features/board-view/board-view-api'
import { leavePageKey } from '@/features/board-view/useBoardView'
import { useLeavePage } from '@/features/board-view/useLeavePage'
import { notifySuccess } from '@/lib/notify'

import { ConfirmContent } from './ConfirmContent'
import { leaveBoard } from './members-api'

export function LeaveBoard({ board }: { board: Board }) {
  const leavePage = useLeavePage(board.id)
  const leaveMutation = useMutation({
    // The live connection closes at the same moment: this says that it was the user's choice.
    mutationKey: leavePageKey(board.id),
    mutationFn: () => leaveBoard(board.id),
    onSuccess: async () => {
      await leavePage()
      notifySuccess('You left the board.')
    },
  })

  return (
    <Dialog onOpenChange={() => leaveMutation.reset()}>
      <DialogTrigger asChild>
        <Button variant="outline" className="cursor-pointer">
          <LogOutIcon aria-hidden />
          Leave board
        </Button>
      </DialogTrigger>
      <DialogContent>
        <ConfirmContent
          title="Leave this board?"
          action="Leave board"
          onConfirm={() => leaveMutation.mutate()}
          isPending={leaveMutation.isPending}
          error={leaveMutation.error}
        >
          You will lose access to "{board.title}" and be unassigned from its
          cards. To come back, you need a new invitation.
        </ConfirmContent>
      </DialogContent>
    </Dialog>
  )
}
