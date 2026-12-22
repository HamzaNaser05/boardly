// One board: its lists side by side, with their cards. The board can be edited and deleted
// here, and its lists added, renamed, dragged and deleted. Cards can be added and dragged here,
// and opened, edited, moved and deleted in the card window.
import { ArrowLeftIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, Outlet, useParams } from 'react-router'

import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { UserAvatar } from '@/components/UserAvatar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { AvatarGroup, AvatarGroupCount } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { LiveStatus } from '@/features/realtime/LiveStatus'
import { useLiveBoard, type LiveState } from '@/features/realtime/useLiveBoard'
import { useSettings } from '@/features/settings/useSettings'
import { ApiError } from '@/lib/api-client'

import { BoardLists } from './BoardLists'
import { BoardMenu } from './BoardMenu'
import type { Board, Member, PermissionKey } from './board-view-api'
import type { CardWindowContext } from './CardWindow'
import type { DateSettings } from './DueDate'
import { LIST_WIDTH } from './list-width'
import { useBoardView } from './useBoardView'
import { useMoveCard } from './useMoveCard'

const HTTP_NOT_FOUND = 404
// The API's answer when the ID in the address is not an ID at all (/boards/abc).
const HTTP_INVALID = 422

const MAX_AVATARS = 5
const SKELETON_LISTS = 3

// The API's own defaults, used only if the settings could not be loaded.
const DEFAULT_DATE_SETTINGS: DateSettings = {
  date_format: 'DD/MM/YYYY',
  time_zone: 'UTC',
}

export function BoardPage() {
  // The route is /boards/:boardId, so it is always there.
  const { boardId = '' } = useParams()
  const {
    board,
    lists,
    cards: savedCards,
    members,
    error,
    isFetching,
    retry,
  } = useBoardView(boardId)
  // Here and not in BoardLists, because the card window moves cards too. Both use the same
  // cards, so a move made in the window shows on the board at once.
  const { cards, move, isMoving } = useMoveCard(boardId, savedCards ?? [])
  const settings = useSettings()

  const isLoaded = Boolean(board && lists && savedCards && members)
  const liveState = useLiveBoard(boardId, isLoaded)

  if (error) {
    const isNotFound =
      error instanceof ApiError &&
      (error.status === HTTP_NOT_FOUND || error.status === HTTP_INVALID)
    if (isNotFound) return <BoardNotFound />
    return (
      <main className="mx-auto w-full max-w-xl space-y-4 px-6 py-10">
        <BackLink />
        <Alert variant="destructive">
          <AlertDescription>{authErrorMessage(error)}</AlertDescription>
        </Alert>
        <Button variant="outline" onClick={retry} disabled={isFetching}>
          {isFetching ? 'Trying...' : 'Try again'}
        </Button>
      </main>
    )
  }

  // Wait for the settings too, so the due dates do not change after they appear.
  if (!board || !lists || !savedCards || !members || settings.isPending) {
    return <BoardSkeleton />
  }

  const dateSettings = settings.data ?? DEFAULT_DATE_SETTINGS
  // Only decides which buttons are shown. The API checks every request again.
  const can = (key: PermissionKey) => board.permissions.includes(key)

  return (
    <BoardFrame>
      <BoardHeader board={board} members={members} liveState={liveState} />
      {lists.length === 0 && (
        <div className="mx-6 space-y-1 rounded-xl border border-dashed border-input px-6 py-16 text-center">
          <h2 className="font-medium">This board has no lists yet</h2>
          <p className="text-sm text-muted-foreground">
            Lists hold the cards, for example "To do", "Doing" and "Done".
          </p>
        </div>
      )}
      {(lists.length > 0 || can('list.create')) && (
        <BoardLists
          board={board}
          lists={lists}
          cards={cards}
          onMoveCard={move}
          dateSettings={dateSettings}
        />
      )}
      {/* The card window appears here when the address is that of a card (see router.tsx). */}
      <Outlet
        context={
          {
            lists,
            cards,
            members,
            dateSettings,
            canEdit: can('card.update'),
            canDelete: can('card.delete'),
            onMoveCard: move,
            isMoving,
          } satisfies CardWindowContext
        }
      />
    </BoardFrame>
  )
}

// Fills exactly the space under the header, so the lists scroll and not the whole page.
// "h-0 grow" means: ask for no height, then take all that is left. min-h-96 keeps the board
// usable on a very low window.
function BoardFrame({ children }: { children: ReactNode }) {
  return (
    <main className="flex h-0 min-h-96 grow flex-col gap-5 pt-6">
      {children}
    </main>
  )
}

function BackLink() {
  return (
    <Link
      to="/boards"
      className="inline-flex items-center gap-1 rounded-md text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      <ArrowLeftIcon aria-hidden className="size-4" />
      Your boards
    </Link>
  )
}

function BoardHeader({
  board,
  members,
  liveState,
}: {
  board: Board
  members: Member[]
  liveState: LiveState
}) {
  return (
    <div className="space-y-1 px-6">
      <BackLink />
      <div className="flex items-start justify-between gap-6">
        <div className="min-w-0 space-y-1">
          <h1 className="line-clamp-2 text-2xl font-bold tracking-tight wrap-anywhere">
            {board.title}
          </h1>
          {board.description && (
            <p className="line-clamp-2 max-w-3xl text-sm wrap-anywhere text-muted-foreground">
              {board.description}
            </p>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-3">
          <LiveStatus state={liveState} />
          <MemberAvatars members={members} />
          <BoardMenu board={board} />
        </div>
      </div>
    </div>
  )
}

// The first members (the Owner comes first) and how many more there are.
function MemberAvatars({ members }: { members: Member[] }) {
  const hidden = members.length - MAX_AVATARS
  return (
    <AvatarGroup role="group" aria-label="Members" className="shrink-0">
      {members.slice(0, MAX_AVATARS).map((member) => (
        <UserAvatar key={member.id} name={member.display_name} />
      ))}
      {hidden > 0 && (
        <AvatarGroupCount role="img" aria-label={`${hidden} more`}>
          +{hidden}
        </AvatarGroupCount>
      )}
    </AvatarGroup>
  )
}

function BoardNotFound() {
  return (
    <main className="mx-auto w-full max-w-xl space-y-2 px-6 py-16">
      <h1 className="text-3xl font-bold tracking-tight">Board not found</h1>
      <p className="text-muted-foreground">
        It may have been deleted, or you do not have access to it.
      </p>
      <p>
        <Link className="font-semibold underline" to="/boards">
          Go to your boards
        </Link>
      </p>
    </main>
  )
}

// The same shape as the board: a back link, a title, then columns with a few cards.
function BoardSkeleton() {
  return (
    <BoardFrame>
      <LoadingPlaceholder className="space-y-5 px-6">
        <div className="space-y-1">
          <Skeleton className="h-5 w-24" />
          <Skeleton className="h-8 w-64" />
        </div>
        <div className="flex gap-4 overflow-hidden">
          {Array.from({ length: SKELETON_LISTS }, (_, index) => (
            <div
              key={index}
              className={`${LIST_WIDTH} space-y-2 rounded-xl border bg-muted p-3`}
            >
              <Skeleton className="h-5 w-32" />
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          ))}
        </div>
      </LoadingPlaceholder>
    </BoardFrame>
  )
}
