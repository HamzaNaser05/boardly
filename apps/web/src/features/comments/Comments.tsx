// The comments of a card, in the card window: newest first, 20 at a time (FR-CMT-01 to
// FR-CMT-04). Comments of other people appear live: see useLiveBoard.ts.
import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query'
import { MessageSquareIcon } from 'lucide-react'

import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import type {
  BoardCard,
  PermissionKey,
} from '@/features/board-view/board-view-api'
import type { DateSettings } from '@/features/board-view/DueDate'
import { boardKeys } from '@/features/board-view/useBoardView'
import { notifySuccess } from '@/lib/notify'

import { CommentForm } from './CommentForm'
import { CommentItem } from './CommentItem'
import {
  addComment,
  deleteComment,
  editComment,
  getComments,
} from './comments-api'

export function Comments({
  card,
  dateSettings,
  can,
}: {
  card: BoardCard
  dateSettings: DateSettings
  // Only decides which buttons are shown. The API checks every request again.
  can: (key: PermissionKey) => boolean
}) {
  const queryClient = useQueryClient()
  const { data: user } = useCurrentUser()
  const queryKey = boardKeys.comments(card.board_id, card.id)

  // "Infinite" = page after page. `pageParam` is the last comment we have: the API answers with
  // the ones before it. Loading again loads every page that is open, from the newest on.
  const query = useInfiniteQuery({
    queryKey,
    queryFn: ({ pageParam, signal }) =>
      getComments(card.board_id, card.id, pageParam, signal),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.comments.at(-1)?.id : undefined,
  })

  // Every change ends like this: show what the API has now, then say that it is saved.
  const afterChange = async (message: string) => {
    await queryClient.invalidateQueries({ queryKey })
    notifySuccess(message)
  }

  const comments = query.data?.pages.flatMap((page) => page.comments)
  // If loading again in the background fails, the comments we have stay on the screen without a
  // message, as on the rest of the board.
  const showError = query.isError && (!comments || query.isFetchNextPageError)

  return (
    <section aria-labelledby="comments-title" className="space-y-4">
      {/* Bigger than the other titles, and with an icon: this is the largest part. */}
      <h3
        id="comments-title"
        className="flex items-center gap-2 text-xl font-bold"
      >
        <MessageSquareIcon aria-hidden className="size-5" />
        Comments
      </h3>
      {can('comment.create') && (
        <CommentForm
          id="new-comment"
          label="Write a comment"
          submitLabel="Comment"
          onSave={async (body) => {
            await addComment(card.board_id, card.id, body)
            await afterChange('Comment added.')
          }}
        />
      )}
      {query.isPending && <CommentsSkeleton />}
      {comments?.length === 0 && (
        <p className="text-muted-foreground">No comments yet</p>
      )}
      {comments && comments.length > 0 && (
        <ul className="space-y-5">
          {comments.map((comment) => {
            const isOwn = user !== undefined && comment.author?.id === user.id
            return (
              <CommentItem
                key={comment.id}
                comment={comment}
                dateSettings={dateSettings}
                canEdit={isOwn && can('comment.update_own')}
                canDelete={
                  (isOwn && can('comment.delete_own')) ||
                  can('comment.delete_any')
                }
                onEdit={async (body) => {
                  await editComment(card.board_id, comment, body)
                  await afterChange('Comment saved.')
                }}
                onDelete={async () => {
                  await deleteComment(card.board_id, comment)
                  await afterChange('Comment deleted.')
                }}
              />
            )
          })}
        </ul>
      )}
      {showError ? (
        <div className="space-y-2">
          <Alert variant="destructive">
            <AlertDescription>{authErrorMessage(query.error)}</AlertDescription>
          </Alert>
          {/* From the start, and not only the page that failed: the comment we asked "before"
              may have been deleted. */}
          <Button
            variant="outline"
            size="sm"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            {query.isFetching ? 'Loading...' : 'Load the comments again'}
          </Button>
        </div>
      ) : (
        query.hasNextPage && (
          <Button
            variant="outline"
            size="sm"
            onClick={() => void query.fetchNextPage()}
            disabled={query.isFetchingNextPage}
          >
            {query.isFetchingNextPage ? 'Loading...' : 'Show older comments'}
          </Button>
        )
      )}
    </section>
  )
}

function CommentsSkeleton() {
  return (
    <LoadingPlaceholder>
      <Skeleton className="h-12 w-full" />
      <Skeleton className="h-12 w-full" />
    </LoadingPlaceholder>
  )
}
