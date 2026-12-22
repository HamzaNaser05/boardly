// What is inside the "Edit board" dialog (FR-BRD-03).
import { useMutation, useQueryClient } from '@tanstack/react-query'

import {
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import type { BoardValues } from '@/features/boards/board-schemas'
import { BoardForm } from '@/features/boards/BoardForm'
import { MY_BOARDS_KEY } from '@/features/boards/useMyBoards'
import { notifySuccess } from '@/lib/notify'

import { updateBoard, type Board } from './board-view-api'
import { boardKeys } from './useBoardView'

export function EditBoardContent({
  board,
  onSaved,
}: {
  board: Board
  onSaved: () => void
}) {
  const queryClient = useQueryClient()

  const updateMutation = useMutation({
    // An empty description removes it: the API then stores "no description".
    mutationFn: (values: BoardValues) => updateBoard(board.id, values),
    onSuccess: async () => {
      // The dashboard shows the title and description too, so its copy is now old.
      void queryClient.invalidateQueries({ queryKey: MY_BOARDS_KEY })
      await queryClient.invalidateQueries({
        queryKey: boardKeys.board(board.id),
      })
      onSaved()
      notifySuccess('Board saved.')
    },
  })

  return (
    <>
      <DialogHeader>
        <DialogTitle>Edit board</DialogTitle>
        <DialogDescription>
          Everyone on this board sees the title and description.
        </DialogDescription>
      </DialogHeader>
      <BoardForm
        defaultValues={{
          title: board.title,
          description: board.description ?? '',
        }}
        onSave={(values) => updateMutation.mutate(values)}
        isSaving={updateMutation.isPending}
        error={updateMutation.error}
        saveLabel="Save"
        savingLabel="Saving..."
      />
    </>
  )
}
