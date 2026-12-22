// The title and description of a card as fields, in the card window (FR-CRD-04).
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'

import { TextareaField } from '@/components/TextareaField'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { DialogTitle } from '@/components/ui/dialog'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { FormField } from '@/features/auth/FormField'
import { notifySuccess } from '@/lib/notify'

import type { BoardCard, CardChanges } from './board-view-api'
import { cardSchema, type CardValues } from './card-schema'
import { useCardEdit } from './useCardEdit'

export function EditCardForm({
  card,
  onClose,
}: {
  card: BoardCard
  onClose: () => void
}) {
  const { save, isSaving, hasConflict, error } = useCardEdit(card, () => {
    onClose()
    notifySuccess('Card saved.')
  })

  const {
    register,
    handleSubmit,
    formState: { errors, dirtyFields },
  } = useForm<CardValues>({
    resolver: zodResolver(cardSchema),
    // If a newer card arrives, a field the user did not touch shows the new text, and a field
    // they changed ("dirty") keeps what they typed.
    values: { title: card.title, description: card.description ?? '' },
    resetOptions: { keepDirtyValues: true },
  })

  const onSubmit = (values: CardValues) => {
    // Send only what the user changed, so the other field cannot replace someone's edit.
    const changes: CardChanges = {}
    if (dirtyFields.title) changes.title = values.title
    if (dirtyFields.description) changes.description = values.description

    if (Object.keys(changes).length === 0) onClose()
    else save(changes)
  }

  return (
    <form
      noValidate
      onSubmit={(event) => {
        void handleSubmit(onSubmit)(event)
      }}
      className="space-y-5"
    >
      <DialogTitle className="text-lg font-semibold">Edit card</DialogTitle>
      {hasConflict && (
        <Alert variant="destructive">
          <AlertTitle>Someone else changed this card</AlertTitle>
          <AlertDescription className="space-y-2">
            <p>
              Your changes are not saved yet. They are still in the fields
              below. Save again to replace the new version, or cancel to keep
              it. The card is now:
            </p>
            <div className="max-h-40 space-y-1 overflow-y-auto rounded-md border bg-card p-3 text-foreground">
              <p className="font-semibold wrap-anywhere">{card.title}</p>
              <p className="wrap-anywhere whitespace-pre-wrap">
                {card.description ?? 'No description'}
              </p>
            </div>
          </AlertDescription>
        </Alert>
      )}
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{authErrorMessage(error)}</AlertDescription>
        </Alert>
      )}
      <FormField
        id="card-title"
        label="Title"
        autoComplete="off"
        autoFocus
        error={errors.title?.message}
        {...register('title')}
      />
      <TextareaField
        id="card-description"
        label="Description (optional)"
        // Grows with the text, but never taller than this: then it scrolls.
        className="max-h-80 min-h-40"
        error={errors.description?.message}
        {...register('description')}
      />
      <div className="flex gap-2">
        <Button type="submit" disabled={isSaving}>
          {isSaving ? 'Saving...' : 'Save'}
        </Button>
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </form>
  )
}
