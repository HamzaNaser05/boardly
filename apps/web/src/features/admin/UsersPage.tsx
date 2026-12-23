// The admin list of users: newest accounts first, 20 at a time, with a search and a filter by group
// (FR-ADM-07).
import { keepPreviousData, useInfiniteQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router'

import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { SearchField } from '@/components/SearchField'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { UserAvatar } from '@/components/UserAvatar'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { useCurrentUser, type User } from '@/features/auth/useCurrentUser'
import { useDebouncedValue } from '@/hooks/useDebouncedValue'
import { usePageTitle } from '@/hooks/usePageTitle'

import {
  adminKeys,
  getUsers,
  SEARCH_MAX_LENGTH,
  type AdminUser,
} from './admin-api'
import { GroupFilter } from './GroupFilter'
import { UserMenu } from './UserMenu'

const SEARCH_DELAY_MS = 300
const SKELETON_ROWS = 5

export function UsersPage() {
  usePageTitle('Users')
  const { data: currentUser } = useCurrentUser()
  const [search, setSearch] = useState('')
  // The group is in the address, so the groups page can link to it.
  const [params, setParams] = useSearchParams()
  // Without this permission there is no dropdown, so nobody could see or remove the filter.
  const canFilter = currentUser?.permissions.includes('group.view') ?? false
  const groupId = canFilter ? (params.get('group_id') ?? undefined) : undefined

  return (
    <main className="mx-auto w-full max-w-4xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold tracking-tight">Users</h1>
      <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
        <SearchField
          label="Search by name or email"
          value={search}
          onChange={setSearch}
          maxLength={SEARCH_MAX_LENGTH}
        />
        {canFilter && (
          <GroupFilter
            groupId={groupId}
            onChange={(id) => setParams(id ? { group_id: id } : {})}
          />
        )}
      </div>
      <Users
        search={useDebouncedValue(search.trim(), SEARCH_DELAY_MS)}
        groupId={groupId}
      />
    </main>
  )
}

function Users({
  search,
  groupId,
}: {
  search: string
  groupId: string | undefined
}) {
  const { data: currentUser } = useCurrentUser()

  // Page after page, like the comments of a card. `pageParam` is the last user we have.
  const query = useInfiniteQuery({
    queryKey: adminKeys.users(search, groupId),
    queryFn: ({ pageParam, signal }) =>
      getUsers(search, groupId, pageParam, signal),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.users.at(-1)?.id : undefined,
    // While a new search loads, the old results stay, so the list does not blink.
    placeholderData: keepPreviousData,
  })

  if (query.isPending) return <UsersSkeleton />

  const users = query.data?.pages.flatMap((page) => page.users)
  // If loading again in the background fails, the users we have stay without a message.
  const showError = query.isError && (!users || query.isFetchNextPageError)

  return (
    <div className="space-y-4">
      {/* Always on the page, so screen readers notice when the text appears. */}
      <p role="status" className="text-muted-foreground empty:hidden">
        {users?.length === 0 &&
          (search ? 'No user matches your search.' : 'Nobody has this group.')}
      </p>
      {users && users.length > 0 && (
        <Card className="py-2">
          <CardContent>
            <ul className="divide-y">
              {users.map((user) => (
                <UserRow key={user.id} user={user} currentUser={currentUser} />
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
          {/* From the start, and not only the page that failed: the user we asked "before" may
              have been deleted. */}
          <Button
            variant="outline"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            {query.isFetching ? 'Loading...' : 'Load the users again'}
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

function UserRow({
  user,
  currentUser,
}: {
  user: AdminUser
  currentUser: User | undefined
}) {
  return (
    <li className="flex items-start gap-2 py-3 sm:items-center">
      <div className="flex min-w-0 flex-1 flex-col gap-2 sm:flex-row sm:items-center sm:gap-4">
        <div className="flex min-w-0 flex-1 items-center gap-3">
          {/* The name is written next to it, so screen readers skip the circle. */}
          <span aria-hidden>
            <UserAvatar name={user.display_name} />
          </span>
          {/* wrap-anywhere: a very long name or email must not push the badges out. */}
          <div className="min-w-0 wrap-anywhere">
            <p className="text-base">
              {user.display_name}
              {user.id === currentUser?.id && (
                <span className="text-muted-foreground"> (you)</span>
              )}
            </p>
            <p className="text-sm text-muted-foreground">{user.email}</p>
          </div>
        </div>
        {/* On a phone they are below the name: start where the name starts. */}
        <div className="flex flex-wrap gap-2 pl-11 sm:max-w-1/2 sm:justify-end sm:pl-0">
          {!user.is_active && <Badge variant="destructive">Deactivated</Badge>}
          {!user.is_verified && <Badge variant="warning">Not verified</Badge>}
          {user.groups.map((group) => (
            <Badge key={group.id}>{group.name}</Badge>
          ))}
        </div>
      </div>
      {currentUser && <UserMenu user={user} currentUser={currentUser} />}
    </li>
  )
}

// The same shape as the rows: a circle, a name above an email, and a group.
function UsersSkeleton() {
  return (
    <LoadingPlaceholder>
      <Card className="py-2">
        <CardContent className="divide-y">
          {Array.from({ length: SKELETON_ROWS }, (_, index) => (
            <div key={index} className="flex items-center gap-3 py-3">
              <Skeleton className="size-8 rounded-full" />
              <div className="flex-1 space-y-1">
                <Skeleton className="h-5 w-40" />
                <Skeleton className="h-5 w-56 max-w-full" />
              </div>
              <Skeleton className="h-5 w-14 rounded-full" />
            </div>
          ))}
        </CardContent>
      </Card>
    </LoadingPlaceholder>
  )
}
