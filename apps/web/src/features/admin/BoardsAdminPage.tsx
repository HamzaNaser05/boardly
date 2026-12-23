// The admin list of every board: newest first, 20 at a time, with a search (FR-ADM-10). A board
// is edited and deleted on its own page, so there are no buttons for that here.
import { keepPreviousData, useInfiniteQuery } from '@tanstack/react-query'
import { HistoryIcon } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { SearchField } from '@/components/SearchField'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import type { BoardLinkState } from '@/features/board-view/board-home'
import type { DateSettings } from '@/features/board-view/DueDate'
import { useSettings } from '@/features/settings/useSettings'
import { useDebouncedValue } from '@/hooks/useDebouncedValue'
import { usePageTitle } from '@/hooks/usePageTitle'
import { dayIn, DEFAULT_DATE_SETTINGS, formatDay } from '@/lib/dates'

import {
  adminKeys,
  getAllBoards,
  SEARCH_MAX_LENGTH,
  type AdminBoard,
} from './admin-api'

const SEARCH_DELAY_MS = 300
const SKELETON_ROWS = 5

export function BoardsAdminPage() {
  usePageTitle('Boards')
  // The search is also in the address, so it is still there when the user comes back from a board.
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(params.get('search') ?? '')

  return (
    <main className="mx-auto w-full max-w-4xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold tracking-tight">Boards</h1>
      <SearchField
        label="Search by title or owner"
        value={search}
        onChange={(text) => {
          setSearch(text)
          // replace: typing must not add a step to the history for every letter.
          setParams(text ? { search: text } : {}, { replace: true })
        }}
        maxLength={SEARCH_MAX_LENGTH}
      />
      <Boards search={useDebouncedValue(search.trim(), SEARCH_DELAY_MS)} />
    </main>
  )
}

function Boards({ search }: { search: string }) {
  const { data: currentUser } = useCurrentUser()
  const settings = useSettings()

  // Page after page, like the list of users. `pageParam` is the last board we have.
  const query = useInfiniteQuery({
    queryKey: adminKeys.boards(search),
    queryFn: ({ pageParam, signal }) => getAllBoards(search, pageParam, signal),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.boards.at(-1)?.id : undefined,
    // While a new search loads, the old results stay, so the list does not blink.
    placeholderData: keepPreviousData,
  })

  // Wait for the settings too, so the dates do not change after they appear.
  if (query.isPending || settings.isPending) return <BoardsSkeleton />

  const boards = query.data?.pages.flatMap((page) => page.boards)
  // If loading again in the background fails, the boards we have stay without a message.
  const showError = query.isError && (!boards || query.isFetchNextPageError)

  return (
    <div className="space-y-4">
      {/* Always on the page, so screen readers notice when the text appears. */}
      <p role="status" className="text-muted-foreground empty:hidden">
        {boards?.length === 0 &&
          (search
            ? 'No board matches your search.'
            : 'There are no boards yet.')}
      </p>
      {boards && boards.length > 0 && (
        <Card className="py-2">
          <CardContent>
            <ul className="divide-y">
              {boards.map((board) => (
                <BoardRow
                  key={board.id}
                  board={board}
                  search={search}
                  dateSettings={settings.data ?? DEFAULT_DATE_SETTINGS}
                  canSeeActivity={
                    currentUser?.permissions.includes('activity.read') ?? false
                  }
                />
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      {showError ? (
        <div className="space-y-2">
          <Alert variant="destructive">
            <AlertDescription>{authErrorMessage(query.error)}</AlertDescription>
          </Alert>
          {/* From the start, and not only the page that failed: the board we asked "before" may
              have been deleted. */}
          <Button
            variant="outline"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            {query.isFetching ? 'Loading...' : 'Load the boards again'}
          </Button>
        </div>
      ) : (
        query.hasNextPage && (
          <Button
            variant="outline"
            onClick={() => void query.fetchNextPage()}
            disabled={query.isFetchingNextPage}
          >
            {query.isFetchingNextPage ? 'Loading...' : 'Show more'}
          </Button>
        )
      )}
    </div>
  )
}

function BoardRow({
  board,
  search,
  dateSettings,
  canSeeActivity,
}: {
  board: AdminBoard
  search: string
  dateSettings: DateSettings
  canSeeActivity: boolean
}) {
  const created = formatDay(
    dayIn(dateSettings.time_zone, new Date(board.created_at)),
    dateSettings.date_format,
  )
  const query = new URLSearchParams(search ? { search } : {}).toString()
  // So the board has a link back to this list, with the same search.
  const linkState: BoardLinkState = {
    adminList: query ? `/admin/boards?${query}` : '/admin/boards',
  }

  return (
    <li className="flex flex-col items-start gap-x-4 gap-y-2 py-3 sm:flex-row sm:items-center">
      {/* wrap-anywhere: a very long title must not push the link out. */}
      <div className="min-w-0 flex-1 wrap-anywhere">
        <Link
          to={`/boards/${board.id}`}
          state={linkState}
          className="rounded-sm text-base font-semibold underline-offset-4 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          {board.title}
        </Link>
        <p className="text-sm text-muted-foreground">
          Owner: {board.owner.display_name} ·{' '}
          {counted(board.member_count, 'member')} ·{' '}
          {counted(board.card_count, 'card')} · Created {created}
        </p>
      </div>
      {canSeeActivity && (
        <Button asChild variant="outline" size="sm">
          <Link
            to={`/admin/activity?board_id=${board.id}`}
            // Which board, for screen readers.
            aria-label={`See activity: ${board.title}`}
          >
            <HistoryIcon aria-hidden />
            See activity
          </Link>
        </Button>
      )}
    </li>
  )
}

// "1 card" or "3 cards".
const counted = (count: number, word: string) =>
  `${count} ${word}${count === 1 ? '' : 's'}`

// The same shape as the rows: a title above the numbers, and a button.
function BoardsSkeleton() {
  return (
    <LoadingPlaceholder>
      <Card className="py-2">
        <CardContent className="divide-y">
          {Array.from({ length: SKELETON_ROWS }, (_, index) => (
            <div key={index} className="flex items-center gap-4 py-3">
              <div className="flex-1 space-y-1">
                <Skeleton className="h-6 w-40" />
                <Skeleton className="h-5 w-80 max-w-full" />
              </div>
              <Skeleton className="h-8 w-28" />
            </div>
          ))}
        </CardContent>
      </Card>
    </LoadingPlaceholder>
  )
}
