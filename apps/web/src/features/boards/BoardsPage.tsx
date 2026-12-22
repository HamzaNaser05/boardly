// The dashboard: every board the user owns or is a member of, with their role on each
// (FR-BRD-02), and the "Create board" button (FR-BRD-01).
import { Link } from 'react-router'

import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardAction,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { useSettings } from '@/features/settings/useSettings'

import type { BoardListItem, BoardRole } from './boards-api'
import { CreateBoardDialog } from './CreateBoardDialog'
import { sortBoards } from './sort-boards'
import { useMyBoards } from './useMyBoards'

// Typed as Record: a new role in the API is a TypeScript error here until it has a label.
const ROLE_LABELS: Record<BoardRole, string> = {
  owner: 'Owner',
  admin: 'Admin',
  editor: 'Editor',
  viewer: 'Viewer',
}

const SKELETON_CARDS = 3

// The cards and their loading placeholders share the same grid.
const GRID = 'grid gap-4 md:grid-cols-2 lg:grid-cols-3'

export function BoardsPage() {
  return (
    <main className="mx-auto w-full max-w-6xl space-y-6 px-6 py-10">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-3xl font-bold tracking-tight">Your boards</h1>
        <CreateBoardDialog />
      </div>
      <BoardGrid />
    </main>
  )
}

// One of four: loading, error, empty, or the boards (NFR-UX-03).
function BoardGrid() {
  const { data: boards, error, isPending, isFetching, refetch } = useMyBoards()
  const settings = useSettings()

  // Wait for the settings too, so the boards do not change places after they appear.
  if (isPending || settings.isPending) return <BoardGridSkeleton />

  // If loading again fails later, `boards` still holds the last list, and we keep showing it.
  if (!boards) {
    return (
      <div className="space-y-4">
        <Alert variant="destructive">
          <AlertDescription>{authErrorMessage(error)}</AlertDescription>
        </Alert>
        <Button
          variant="outline"
          onClick={() => void refetch()}
          disabled={isFetching}
        >
          {isFetching ? 'Trying...' : 'Try again'}
        </Button>
      </div>
    )
  }

  if (boards.length === 0) {
    return (
      <div className="space-y-1 rounded-xl border border-dashed border-input px-6 py-16 text-center">
        <h2 className="font-medium">You have no boards yet</h2>
        <p className="text-sm text-muted-foreground">
          Use the "Create board" button to make your first one.
        </p>
      </div>
    )
  }

  // The settings could not be loaded: use the API's default order instead of showing nothing.
  const sort = settings.data?.dashboard_sort ?? 'last_activity'
  return (
    <ul className={GRID}>
      {sortBoards(boards, sort).map((board) => (
        <li key={board.id}>
          <Link
            to={`/boards/${board.id}`}
            className="group block h-full rounded-xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <BoardCard board={board} />
          </Link>
        </li>
      ))}
    </ul>
  )
}

function BoardCard({ board }: { board: BoardListItem }) {
  return (
    <Card className="h-full transition-shadow group-hover:ring-ring">
      <CardHeader>
        {/* wrap-anywhere: a very long word must not push the role out of the card. */}
        <CardTitle className="line-clamp-2 wrap-anywhere">
          <h2>{board.title}</h2>
        </CardTitle>
        <CardAction>
          <Badge>{ROLE_LABELS[board.role]}</Badge>
        </CardAction>
        <CardDescription className="line-clamp-2 wrap-anywhere">
          {board.description ?? 'No description'}
        </CardDescription>
      </CardHeader>
    </Card>
  )
}

// The same shape as BoardCard: a title, a role and one line of description.
function BoardGridSkeleton() {
  return (
    <LoadingPlaceholder>
      <div className={GRID}>
        {Array.from({ length: SKELETON_CARDS }, (_, index) => (
          <Card key={index}>
            <CardHeader>
              <Skeleton className="h-6 w-40" />
              <CardAction>
                <Skeleton className="h-5 w-14 rounded-full" />
              </CardAction>
              <Skeleton className="h-5 w-full" />
            </CardHeader>
          </Card>
        ))}
      </div>
    </LoadingPlaceholder>
  )
}
