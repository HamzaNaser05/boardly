// The title and description form of a board, inside a dialog. "Create board" and "Edit board"
// both use it: each one gives its own values and says what saving does.
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'

import { TextareaField } from '@/components/TextareaField'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { DialogClose, DialogFooter } from '@/components/ui/dialog'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { FormField } from '@/features/auth/FormField'

import { boardSchema, type BoardValues } from './board-schemas'

export function BoardForm({
  defaultValues,
  onSave,
  isSaving,
  error,
  saveLabel,
  savingLabel,
}: {
  defaultValues: BoardValues
  onSave: (values: BoardValues) => void
  isSaving: boolean
  // Why the last save failed, or null.
  error: Error | null
  saveLabel: string
  savingLabel: string
}) {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<BoardValues>({
    resolver: zodResolver(boardSchema),
    defaultValues,
  })

  return (
    <form
      noValidate
      onSubmit={(event) => {
        void handleSubmit(onSave)(event)
      }}
      // Fills the window, so the buttons are at the bottom.
      className="flex grow flex-col gap-5"
    >
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{authErrorMessage(error)}</AlertDescription>
        </Alert>
      )}
      <FormField
        id="board-title"
        label="Title"
        autoComplete="off"
        error={errors.title?.message}
        {...register('title')}
      />
      <TextareaField
        id="board-description"
        label="Description (optional)"
        // Grows with the text up to max-h, and then it scrolls.
        className="max-h-48 min-h-32"
        error={errors.description?.message}
        {...register('description')}
      />
      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline">
            Cancel
          </Button>
        </DialogClose>
        <Button type="submit" disabled={isSaving}>
          {isSaving ? savingLabel : saveLabel}
        </Button>
      </DialogFooter>
    </form>
  )
}
