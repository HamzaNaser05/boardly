// The title and description form of a board, inside a dialog. "Create board" and "Edit board"
// both use it: each one gives its own values and says what saving does.
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { DialogClose, DialogFooter } from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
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

  const descriptionError = errors.description?.message

  return (
    <form
      noValidate
      onSubmit={(event) => {
        void handleSubmit(onSave)(event)
      }}
      className="space-y-4"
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
        <Button type="submit" disabled={isSaving}>
          {isSaving ? savingLabel : saveLabel}
        </Button>
      </DialogFooter>
    </form>
  )
}
