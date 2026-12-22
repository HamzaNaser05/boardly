// Sets, changes or removes the due date of a card, in the card window (FR-CRD-05).
import { useState } from 'react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { formatDay } from '@/lib/dates'
import { notifySuccess } from '@/lib/notify'

import type { BoardCard } from './board-view-api'
import type { DateSettings } from './DueDate'
import { useCardEdit } from './useCardEdit'

// Without it the browser accepts years of 6 digits, which the API refuses.
const LATEST_DATE = '9999-12-31'

export function EditDueDateForm({
  card,
  dateSettings,
  onClose,
}: {
  card: BoardCard
  dateSettings: DateSettings
  onClose: () => void
}) {
  const { save, isSaving, hasConflict, error } = useCardEdit(
    card,
    (changes) => {
      onClose()
      notifySuccess(
        changes.due_date === null ? 'Due date removed.' : 'Due date saved.',
      )
    },
  )
  // The browser's date field gives and takes "2027-01-15", the same as the API.
  const [day, setDay] = useState(card.due_date ?? '')

  return (
    // The browser itself checks "required" and "max", and tells the user what is wrong.
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (day === card.due_date) onClose()
        else save({ due_date: day })
      }}
      className="space-y-3"
    >
      {hasConflict && (
        <Alert variant="destructive">
          <AlertDescription>
            Someone else changed this card, so your date is not saved yet. The
            due date is now:{' '}
            {card.due_date
              ? formatDay(card.due_date, dateSettings.date_format)
              : 'none'}
            . Save again to use yours.
          </AlertDescription>
        </Alert>
      )}
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{authErrorMessage(error)}</AlertDescription>
        </Alert>
      )}
      <Input
        type="date"
        aria-label="Due date"
        autoFocus
        required
        max={LATEST_DATE}
        value={day}
        onChange={(event) => setDay(event.target.value)}
      />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={isSaving}>
          {isSaving ? 'Saving...' : 'Save'}
        </Button>
        {card.due_date && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={isSaving}
            onClick={() => save({ due_date: null })}
          >
            Remove
          </Button>
        )}
        <Button type="button" size="sm" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </form>
  )
}
