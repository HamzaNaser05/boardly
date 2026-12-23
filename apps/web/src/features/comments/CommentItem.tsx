// One comment: who wrote it, when, the text, and the buttons the user may use (FR-CMT-02,
// FR-CMT-03).
import { useState } from 'react'

import { UserAvatar } from '@/components/UserAvatar'
import { Button } from '@/components/ui/button'
import type { DateSettings } from '@/features/board-view/DueDate'
import { formatMoment } from '@/lib/dates'

import { CommentForm } from './CommentForm'
import type { Comment } from './comments-api'
import { DeleteComment } from './DeleteComment'

const DELETED_USER = 'Deleted user'

export function CommentItem({
  comment,
  dateSettings,
  canEdit,
  canDelete,
  onEdit,
  onDelete,
}: {
  comment: Comment
  dateSettings: DateSettings
  canEdit: boolean
  canDelete: boolean
  onEdit: (body: string) => Promise<void>
  onDelete: () => Promise<void>
}) {
  const [isEditing, setIsEditing] = useState(false)
  // After editing, the keyboard focus goes back to the "Edit" button.
  const [wasEdited, setWasEdited] = useState(false)

  const authorName = comment.author?.display_name ?? DELETED_USER
  const stopEditing = () => {
    setIsEditing(false)
    setWasEdited(true)
  }

  return (
    <li className="flex gap-3">
      {/* The name is written next to it, so screen readers skip the circle. */}
      <span aria-hidden>
        <UserAvatar name={authorName} size="sm" />
      </span>
      <div className="min-w-0 grow space-y-1">
        <p className="text-sm wrap-anywhere">
          <span className="font-semibold">{authorName}</span>{' '}
          <span className="text-muted-foreground">
            <time dateTime={comment.created_at}>
              {formatMoment(comment.created_at, dateSettings)}
            </time>
            {comment.edited_at && ' · edited'}
          </span>
        </p>
        {isEditing ? (
          <CommentForm
            id={`comment-${comment.id}`}
            label="Edit comment"
            submitLabel="Save"
            savedBody={comment.body}
            onSave={async (body) => {
              await onEdit(body)
              stopEditing()
            }}
            onCancel={stopEditing}
          />
        ) : (
          <>
            {/* Plain text: keep the line breaks the user typed. */}
            <p className="leading-relaxed wrap-anywhere whitespace-pre-wrap">
              {comment.body}
            </p>
            {(canEdit || canDelete) && (
              // -ml-2: the text of the first button lines up with the comment.
              <div className="-ml-2 flex gap-1 text-muted-foreground">
                {canEdit && (
                  <Button
                    variant="ghost"
                    size="xs"
                    autoFocus={wasEdited}
                    onClick={() => setIsEditing(true)}
                  >
                    Edit
                  </Button>
                )}
                {canDelete && <DeleteComment onDelete={onDelete} />}
              </div>
            )}
          </>
        )}
      </div>
    </li>
  )
}
