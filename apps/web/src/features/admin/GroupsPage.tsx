// The admin page of the permission groups: what each one allows, and the actions for the custom
// ones (FR-ADM-03).
import { useQuery } from '@tanstack/react-query'
import { PlusIcon } from 'lucide-react'
import { useState } from 'react'

import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Dialog, DialogContent, DialogTrigger } from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { useCurrentUser, type User } from '@/features/auth/useCurrentUser'
import { usePageTitle } from '@/hooks/usePageTitle'

import {
  adminKeys,
  getGroups,
  getPermissions,
  type Group,
  type Permission,
} from './admin-api'
import { GroupForm } from './GroupForm'
import { GroupRow } from './GroupRow'

// The three built-in groups for the whole app.
const SKELETON_ROWS = 3

export function GroupsPage() {
  usePageTitle('Groups')
  const { data: currentUser } = useCurrentUser()
  const groupsQuery = useQuery({
    queryKey: adminKeys.groups,
    queryFn: ({ signal }) => getGroups(signal),
  })
  const permissionsQuery = useQuery({
    queryKey: adminKeys.permissions,
    queryFn: ({ signal }) => getPermissions(signal),
  })

  const groups = groupsQuery.data
  const permissions = permissionsQuery.data
  const error = groupsQuery.error ?? permissionsQuery.error
  const isFetching = groupsQuery.isFetching || permissionsQuery.isFetching

  const loadAgain = () => {
    void groupsQuery.refetch()
    void permissionsQuery.refetch()
  }

  return (
    <main className="mx-auto w-full max-w-4xl space-y-6 px-6 py-10">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl font-bold tracking-tight">Groups</h1>
        {permissions && currentUser?.permissions.includes('group.create') && (
          <CreateGroup permissions={permissions} currentUser={currentUser} />
        )}
      </div>
      {groups && permissions ? (
        <>
          <GroupSection
            title="For the whole app"
            note="Given to a user on the Users page. The permissions count on every board."
            groups={groups.filter((group) => group.scope === 'system')}
            permissions={permissions}
            currentUser={currentUser}
          />
          <GroupSection
            title="For one board"
            note="The roles of the members of a board. They count on that board only."
            groups={groups.filter((group) => group.scope === 'board')}
            permissions={permissions}
            currentUser={currentUser}
          />
        </>
      ) : error ? (
        <div className="space-y-4">
          <Alert variant="destructive">
            <AlertDescription>{authErrorMessage(error)}</AlertDescription>
          </Alert>
          <Button variant="outline" onClick={loadAgain} disabled={isFetching}>
            {isFetching ? 'Trying...' : 'Try again'}
          </Button>
        </div>
      ) : (
        <GroupsSkeleton />
      )}
    </main>
  )
}

function CreateGroup({
  permissions,
  currentUser,
}: {
  permissions: Permission[]
  currentUser: User
}) {
  const [open, setOpen] = useState(false)

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <PlusIcon aria-hidden />
          Create group
        </Button>
      </DialogTrigger>
      <DialogContent>
        {/* Closing the window removes the form, so it starts empty the next time. */}
        <GroupForm
          permissions={permissions}
          currentUser={currentUser}
          onSaved={() => setOpen(false)}
        />
      </DialogContent>
    </Dialog>
  )
}

function GroupSection({
  title,
  note,
  groups,
  permissions,
  currentUser,
}: {
  title: string
  note: string
  groups: Group[]
  permissions: Permission[]
  currentUser: User | undefined
}) {
  return (
    <section className="space-y-3">
      <div>
        <h2 className="text-xl font-bold">{title}</h2>
        <p className="text-sm text-muted-foreground">{note}</p>
      </div>
      <Card className="py-2">
        <CardContent>
          <ul className="divide-y">
            {groups.map((group) => (
              <GroupRow
                key={group.id}
                group={group}
                permissions={permissions}
                currentUser={currentUser}
              />
            ))}
          </ul>
        </CardContent>
      </Card>
    </section>
  )
}

// The same shape as the first section: a title, a note, and rows with a name and a count.
function GroupsSkeleton() {
  return (
    <LoadingPlaceholder>
      <div className="space-y-3">
        <div>
          <Skeleton className="h-7 w-44" />
          <Skeleton className="mt-1 h-4 w-80 max-w-full" />
        </div>
        <Card className="py-2">
          <CardContent className="divide-y">
            {Array.from({ length: SKELETON_ROWS }, (_, index) => (
              <div key={index} className="space-y-1 py-3 pl-7">
                <Skeleton className="h-6 w-32" />
                <Skeleton className="h-4 w-24" />
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </LoadingPlaceholder>
  )
}
