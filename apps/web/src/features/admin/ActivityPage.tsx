// The admin activity log: every change on boards, groups and accounts, newest first, with
// filters (FR-ADM-09). The filters are in the address, so they stay after a reload.
import {
  keepPreviousData,
  useInfiniteQuery,
  useQueryClient,
  type InfiniteData,
} from '@tanstack/react-query'
import { RefreshCwIcon } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router'

import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { useSettings } from '@/features/settings/useSettings'
import { usePageTitle } from '@/hooks/usePageTitle'
import { DEFAULT_DATE_SETTINGS } from '@/lib/dates'
import { notifyError, notifySuccess } from '@/lib/notify'
import { cn } from '@/lib/utils'

import { isSavedEvent } from './activity-events'
import { ActivityFilterBar } from './ActivityFilterBar'
import { ActivityRow } from './ActivityRow'
import { adminKeys, getActivity, type ActivityFilters } from './admin-api'

const UPDATE_INTERVAL_MS = 30_000
const SKELETON_ROWS = 6

// The automatic updates stop after "Show more": new rows would move the older ones that the
// user is reading, and every update would load all the pages again.
const isOnFirstPage = (data: InfiniteData<unknown> | undefined) =>
  (data?.pages.length ?? 0) <= 1

export function ActivityPage() {
  usePageTitle('Activity log')
  const [params, setParams] = useSearchParams()
  const event = params.get('event')
  const filters: ActivityFilters = {
    boardId: params.get('board_id') ?? undefined,
    actorId: params.get('actor_id') ?? undefined,
    event: isSavedEvent(event) ? event : undefined,
  }

  const settings = useSettings()
  const queryClient = useQueryClient()
  const [isRefreshing, setIsRefreshing] = useState(false)

  const queryKey = adminKeys.activity(filters)
  // `pageParam` is the last change we have.
  const query = useInfiniteQuery({
    queryKey,
    queryFn: ({ pageParam, signal }) => getActivity(filters, pageParam, signal),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.activities.at(-1)?.id : undefined,
    // While another filter loads, the old rows stay, so the list does not blink.
    placeholderData: keepPreviousData,
    // TanStack Query also stops this while the browser tab is hidden.
    refetchInterval: ({ state }) =>
      isOnFirstPage(state.data) && UPDATE_INTERVAL_MS,
    // When the user comes back to the tab.
    refetchOnWindowFocus: ({ state }) => isOnFirstPage(state.data),
    refetchOnReconnect: ({ state }) => isOnFirstPage(state.data),
    // Forget the rows when leaving the page, so it always opens with the newest ones.
    gcTime: 0,
  })

  // The newest rows, at once. Drops the older pages, so the automatic updates start again.
  const refresh = async () => {
    queryClient.setQueryData<typeof query.data>(
      queryKey,
      (data) =>
        data && {
          pages: data.pages.slice(0, 1),
          pageParams: data.pageParams.slice(0, 1),
        },
    )
    setIsRefreshing(true)
    const { error } = await query.refetch()
    setIsRefreshing(false)
    // Only for the button: a toast at every automatic update would be too much.
    if (!error) notifySuccess('Activity log refreshed.')
    // The old rows stay on the page, so say that they are old.
    else if (query.data) notifyError(authErrorMessage(error))
  }

  // The names of all the pages together.
  const names = Object.assign(
    {},
    ...(query.data?.pages.map((page) => page.names) ?? []),
  ) as Record<string, string>
  const activities = query.data?.pages.flatMap((page) => page.activities)
  // If an automatic update fails, the rows we have stay without a message: the next one comes
  // in 30 seconds.
  const showError = query.isError && (!activities || query.isFetchNextPageError)

  return (
    <main className="mx-auto w-full max-w-4xl space-y-6 px-6 py-10">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <h1 className="text-3xl font-bold tracking-tight">Activity log</h1>
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-sm text-muted-foreground">
            {isOnFirstPage(query.data)
              ? 'Updates every 30 seconds'
              : 'Automatic updates are paused'}
          </p>
          <Button
            variant="outline"
            onClick={() => void refresh()}
            disabled={isRefreshing || query.isPending}
          >
            <RefreshCwIcon
              aria-hidden
              className={cn(isRefreshing && 'animate-spin')}
            />
            Refresh
          </Button>
        </div>
      </div>

      <ActivityFilterBar
        filters={filters}
        // Until the first answer we do not know the names.
        names={query.data && names}
        params={params}
        onChange={setParams}
      />

      {/* Always on the page, so screen readers notice when the text appears. */}
      <p role="status" className="text-muted-foreground empty:hidden">
        {activities?.length === 0 && 'No activity to show.'}
      </p>
      {/* Wait for the settings too, so the times do not change after they appear. */}
      {query.isPending || settings.isPending ? (
        <ActivitySkeleton />
      ) : (
        activities &&
        activities.length > 0 && (
          <Card className="py-2">
            <CardContent>
              <ul className="divide-y">
                {activities.map((activity) => (
                  <ActivityRow
                    key={activity.id}
                    activity={activity}
                    names={names}
                    dateSettings={settings.data ?? DEFAULT_DATE_SETTINGS}
                    params={params}
                  />
                ))}
              </ul>
            </CardContent>
          </Card>
        )
      )}
      {showError ? (
        <Alert variant="destructive">
          <AlertDescription>{authErrorMessage(query.error)}</AlertDescription>
        </Alert>
      ) : null}
      {query.hasNextPage && (
        <Button
          variant="outline"
          onClick={() => void query.fetchNextPage()}
          disabled={query.isFetchingNextPage || query.isPlaceholderData}
        >
          {query.isFetchingNextPage ? 'Loading...' : 'Show more'}
        </Button>
      )}
    </main>
  )
}

// The same shape as the rows: a circle, and a sentence above the board and the time.
function ActivitySkeleton() {
  return (
    <LoadingPlaceholder>
      <Card className="py-2">
        <CardContent className="divide-y">
          {Array.from({ length: SKELETON_ROWS }, (_, index) => (
            <div key={index} className="flex items-center gap-3 py-3">
              <Skeleton className="size-8 rounded-full" />
              <div className="flex-1 space-y-1">
                <Skeleton className="h-5 w-96 max-w-full" />
                <Skeleton className="h-5 w-48 max-w-full" />
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </LoadingPlaceholder>
  )
}
