// The "Create board" dialog (FR-BRD-01). The dashboard opens it from two places, so each one
// gives its own button.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { notifySuccess } from '@/lib/notify'

import { BoardForm } from './BoardForm'
import { createBoard } from './boards-api'
import { MY_BOARDS_KEY } from './useMyBoards'

export function CreateBoardDialog({ button }: { button: ReactNode }) {
  const [open, setOpen] = useState(false)

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>{button}</DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Create board</DialogTitle>
          <DialogDescription>
            You will be the Owner of the new board.
          </DialogDescription>
        </DialogHeader>
        {/* Closing the dialog removes the form, so it starts empty the next time. */}
        <CreateBoardForm onCreated={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  )
}

function CreateBoardForm({ onCreated }: { onCreated: () => void }) {
  const queryClient = useQueryClient()

  const createMutation = useMutation({
    mutationFn: createBoard,
    onSuccess: () => {
      onCreated()
      notifySuccess('Board created.')
      // Load the list again: it also holds the user's role, which this answer does not.
      void queryClient.invalidateQueries({ queryKey: MY_BOARDS_KEY })
    },
  })

  return (
    <BoardForm
      defaultValues={{ title: '', description: '' }}
      onSave={(values) => createMutation.mutate(values)}
      isSaving={createMutation.isPending}
      error={createMutation.error}
      saveLabel="Create"
      savingLabel="Creating..."
    />
  )
}
