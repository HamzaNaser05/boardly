// The "Create board" button and its dialog (FR-BRD-01).
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { PlusIcon } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { FormField } from '@/features/auth/FormField'
import { notifySuccess } from '@/lib/notify'

import { boardSchema, type BoardValues } from './board-schemas'
import { createBoard } from './boards-api'
import { MY_BOARDS_KEY } from './useMyBoards'

export function CreateBoardDialog() {
  const [open, setOpen] = useState(false)

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <PlusIcon aria-hidden />
          Create board
        </Button>
      </DialogTrigger>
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

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<BoardValues>({
    resolver: zodResolver(boardSchema),
    defaultValues: { title: '', description: '' },
  })

  const createMutation = useMutation({
    mutationFn: createBoard,
    onSuccess: () => {
      onCreated()
      notifySuccess('Board created.')
      // Load the list again: it also holds the user's role, which this answer does not.
      void queryClient.invalidateQueries({ queryKey: MY_BOARDS_KEY })
    },
  })

  const descriptionError = errors.description?.message

  return (
    <form
      noValidate
      onSubmit={(event) => {
        void handleSubmit((values) => createMutation.mutate(values))(event)
      }}
      className="space-y-4"
    >
      {createMutation.isError && (
        <Alert variant="destructive">
          <AlertDescription>
            {authErrorMessage(createMutation.error)}
          </AlertDescription>
        </Alert>
      )}
      <FormField
        id="board-title"
        label="Title"
        autoComplete="off"
        error={errors.title?.message}
        {...register('title')}
      />
      <div className="space-y-2">
        <Label htmlFor="board-description">Description (optional)</Label>
        <Textarea
          id="board-description"
          // Grows with the text, but never taller than this: then it scrolls.
          className="max-h-48"
          aria-invalid={descriptionError ? true : undefined}
          aria-describedby={
            descriptionError ? 'board-description-error' : undefined
          }
          {...register('description')}
        />
        {descriptionError && (
          <p id="board-description-error" className="text-sm text-destructive">
            {descriptionError}
          </p>
        )}
      </div>
      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline">
            Cancel
          </Button>
        </DialogClose>
        <Button type="submit" disabled={createMutation.isPending}>
          {createMutation.isPending ? 'Creating...' : 'Create'}
        </Button>
      </DialogFooter>
    </form>
  )
}
