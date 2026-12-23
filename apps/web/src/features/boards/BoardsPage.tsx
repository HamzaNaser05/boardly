// The dashboard: every board the user owns or is a member of, with their role on each
// (FR-BRD-02), with search and sorting, and the "Create board" button (FR-BRD-01).
import { PlusIcon } from 'lucide-react'
import { useState, type ComponentProps, type ReactNode } from 'react'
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
import { usePageTitle } from '@/hooks/usePageTitle'
import { ROLE_LABELS } from '@/lib/role-labels'

import type { BoardListItem } from './boards-api'
import { BoardsToolbar } from './BoardsToolbar'
import { CreateBoardDialog } from './CreateBoardDialog'
import { searchBoards } from './search-boards'
import { sortBoards } from './sort-boards'
import { useDashboardSort } from './useDashboardSort'
import { useMyBoards } from './useMyBoards'

const SKELETON_CARDS = 3

// The cards and their loading placeholders share the same grid.
const GRID = 'grid gap-4 md:grid-cols-2 lg:grid-cols-3'

export function BoardsPage() {
  usePageTitle('Your boards')
  return (
    <main className="mx-auto w-full max-w-6xl space-y-6 px-6 py-10">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-3xl font-bold tracking-tight">Your boards</h1>
        <CreateBoardDialog
          button={
            <Button>
              <PlusIcon aria-hidden />
              Create board
            </Button>
          }
        />
      </div>
      <Boards />
    </main>
  )
}

// One of four: loading, error, empty, or the boards (NFR-UX-03).
function Boards() {
  const { data: boards, error, isPending, isFetching, refetch } = useMyBoards()
  const { sort, changeSort, isLoading } = useDashboardSort()
  const [search, setSearch] = useState('')

  // Wait for the settings too, so the boards do not change places after they appear.
  if (isPending || isLoading) return <BoardGridSkeleton />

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

  const found = sortBoards(searchBoards(boards, search), sort)
  return (
    <>
      <BoardsToolbar
        search={search}
        onSearch={setSearch}
        sort={sort}
        onSort={changeSort}
      />
      {/* Always on the page, so screen readers notice when the text appears. */}
      <p role="status" className="text-muted-foreground empty:hidden">
        {found.length === 0 && 'No board matches your search.'}
      </p>
      <BoardGroups boards={found} isSearching={search.trim() !== ''} />
    </>
  )
}

// The user's own boards first, then the ones other people shared with them.
function BoardGroups({
  boards,
  isSearching,
}: {
  boards: BoardListItem[]
  isSearching: boolean
}) {
  const own = boards.filter((board) => board.role === 'owner')
  const shared = boards.filter((board) => board.role !== 'owner')

  return (
    <>
      {/* While searching, only show what was found. */}
      {(own.length > 0 || !isSearching) && (
        <BoardGroup
          title="Owned by you"
          // With one group there is nothing to tell apart, so only screen readers get the title.
          hideTitle={shared.length === 0}
          boards={own}
        >
          {!isSearching && (
            <li>
              <CreateBoardDialog button={<CreateBoardTile />} />
            </li>
          )}
        </BoardGroup>
      )}
      {shared.length > 0 && (
        <BoardGroup title="Shared with you" boards={shared} />
      )}
    </>
  )
}

function BoardGroup({
  title,
  hideTitle = false,
  boards,
  children,
}: {
  title: string
  hideTitle?: boolean
  boards: BoardListItem[]
  // What comes after the last board.
  children?: ReactNode
}) {
  return (
    <section className="space-y-3">
      <h2 className={hideTitle ? 'sr-only' : 'text-lg font-bold'}>{title}</h2>
      <ul className={GRID}>
        {boards.map((board) => (
          <li key={board.id}>
            <Link
              to={`/boards/${board.id}`}
              className="group block h-full rounded-xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <BoardCard board={board} />
            </Link>
          </li>
        ))}
        {children}
      </ul>
    </section>
  )
}

// A second "Create board" button, the size of a board. DialogTrigger gives it the props that
// open the dialog.
function CreateBoardTile(props: ComponentProps<typeof Button>) {
  return (
    <Button
      variant="outline"
      className="h-full min-h-24 w-full rounded-xl border-dashed text-muted-foreground"
      {...props}
    >
      <PlusIcon aria-hidden />
      Create a new board
    </Button>
  )
}

function BoardCard({ board }: { board: BoardListItem }) {
  return (
    <Card className="h-full transition group-hover:bg-muted group-hover:ring-2 group-hover:ring-ring">
      <CardHeader>
        {/* wrap-anywhere: a very long word must not push the role out of the card. */}
        <CardTitle className="line-clamp-2 font-bold wrap-anywhere">
          <h3>{board.title}</h3>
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

// The same shape as the loaded page: search and sorting, then cards with a title, a role and one
// line of description.
function BoardGridSkeleton() {
  return (
    <LoadingPlaceholder className="space-y-6">
      <div className="flex flex-wrap justify-between gap-3">
        <Skeleton className="h-10 w-full sm:w-80" />
        <Skeleton className="h-10 w-54" />
      </div>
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
