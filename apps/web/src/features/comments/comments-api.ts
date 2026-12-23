// The calls that load and change the comments of a card.
import { apiFetch } from '@/lib/api-client'
import type { components } from '@/lib/api-types'

export type Comment = components['schemas']['CommentRead']
type CommentPage = components['schemas']['CommentPage']

const commentsPath = (boardId: string, cardId: string) =>
  `/boards/${boardId}/cards/${cardId}/comments`

// The newest comments, or the ones older than the comment `before` (FR-CMT-04).
export function getComments(
  boardId: string,
  cardId: string,
  before: string | undefined,
  signal?: AbortSignal,
) {
  const query = before ? `?before=${before}` : ''
  return apiFetch<CommentPage>(commentsPath(boardId, cardId) + query, {
    signal,
  })
}

export function addComment(boardId: string, cardId: string, body: string) {
  return apiFetch<Comment>(commentsPath(boardId, cardId), {
    method: 'POST',
    body: { body },
  })
}

// Only the author can (FR-CMT-03).
export function editComment(boardId: string, comment: Comment, body: string) {
  return apiFetch<Comment>(
    `${commentsPath(boardId, comment.card_id)}/${comment.id}`,
    { method: 'PATCH', body: { body } },
  )
}

export function deleteComment(boardId: string, comment: Comment) {
  return apiFetch<void>(
    `${commentsPath(boardId, comment.card_id)}/${comment.id}`,
    { method: 'DELETE' },
  )
}
