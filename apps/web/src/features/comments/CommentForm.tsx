// The text box for a new comment (FR-CMT-01), and for editing one (FR-CMT-03).
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'

import { TextareaField } from '@/components/TextareaField'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { authErrorMessage } from '@/features/auth/auth-errors'

import { commentSchema, type CommentValues } from './comment-schema'
import { unsavedMark } from './unsaved-comment'

export function CommentForm({
  id,
  label,
  submitLabel,
  savedBody = '',
  onSave,
  onCancel,
}: {
  id: string
  label: string
  submitLabel: string
  // The text the box starts with. Empty for a new comment.
  savedBody?: string
  // Saves the text. The box keeps it, with a message, if this fails.
  onSave: (body: string) => Promise<void>
  // Only when editing: closes the form without saving.
  onCancel?: () => void
}) {
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isDirty },
  } = useForm<CommentValues>({
    resolver: zodResolver(commentSchema),
    defaultValues: { body: savedBody },
  })

  const saveMutation = useMutation({
    mutationFn: ({ body }: CommentValues) => onSave(body),
    // Empties the box for the next comment. (When editing, the form is closed by now.)
    onSuccess: () => reset(),
  })

  const isEditing = onCancel !== undefined

  return (
    <form
      noValidate
      {...unsavedMark(isEditing || isDirty)}
      onSubmit={(event) => {
        void handleSubmit((values) => {
          // Nothing changed: do not save, or the comment would say "edited".
          if (isEditing && values.body === savedBody) onCancel()
          else saveMutation.mutate(values)
        })(event)
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape') onCancel?.()
      }}
      className="space-y-2"
    >
      <TextareaField
        id={id}
        label={label}
        // Grows with the text, but never taller than this: then it scrolls.
        className="max-h-60"
        autoFocus={isEditing}
        // Text typed while saving would be lost when the box is emptied.
        readOnly={saveMutation.isPending}
        error={errors.body?.message}
        {...register('body')}
      />
      {saveMutation.isError && (
        <Alert variant="destructive">
          <AlertDescription>
            {authErrorMessage(saveMutation.error)}
          </AlertDescription>
        </Alert>
      )}
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={saveMutation.isPending}>
          {saveMutation.isPending ? 'Saving...' : submitLabel}
        </Button>
        {isEditing && (
          <Button type="button" variant="outline" size="sm" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  )
}
