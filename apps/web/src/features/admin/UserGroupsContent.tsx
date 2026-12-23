// What is inside the "Manage groups" window: every system group with a checkbox (FR-ADM-04).
// Each click is saved at once, because the API changes one group at a time.
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { ConfirmContent } from '@/components/ConfirmContent'
import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { authErrorMessage } from '@/features/auth/auth-errors'
import type { User } from '@/features/auth/useCurrentUser'
import { cn } from '@/lib/utils'

import {
  adminKeys,
  getGroups,
  giveGroup,
  takeGroup,
  type AdminUser,
  type Group,
} from './admin-api'
import { useUserChange } from './useUserChange'

// The three built-in ones: Super Admin, Auditor and User.
const SKELETON_ROWS = 3

type GroupChange = { group: Group; give: boolean }

export function UserGroupsContent({
  user,
  currentUser,
}: {
  user: AdminUser
  currentUser: User
}) {
  // The group that the logged-in user wants to take away from themselves.
  const [ownGroup, setOwnGroup] = useState<Group | null>(null)

  const groupsQuery = useQuery({
    queryKey: adminKeys.groups,
    queryFn: ({ signal }) => getGroups(signal),
  })
  // The others (Owner, Admin, ...) are given on a board.
  const groups = groupsQuery.data?.filter((group) => group.scope === 'system')

  const groupMutation = useUserChange({
    user,
    save: ({ group, give }: GroupChange) =>
      give ? giveGroup(user.id, group.id) : takeGroup(user.id, group.id),
    message: ({ group, give }) =>
      give
        ? `${user.display_name} now has the group "${group.name}".`
        : `${user.display_name} no longer has the group "${group.name}".`,
    onSaved: () => setOwnGroup(null),
  })

  const changeGroup = (group: Group, give: boolean) => {
    // One change at a time. The checkboxes are not disabled: that would lose the focus.
    if (groupMutation.isPending) return
    if (!give && user.id === currentUser.id) {
      groupMutation.reset()
      setOwnGroup(group)
    } else {
      groupMutation.mutate({ group, give })
    }
  }

  const hasGroup = (group: Group) => {
    // While it is being saved, show the new choice. If the API refuses, the old one is back.
    if (
      groupMutation.isPending &&
      groupMutation.variables.group.id === group.id
    ) {
      return groupMutation.variables.give
    }
    return user.groups.some(({ id }) => id === group.id)
  }

  // Why this group cannot be changed, or null. The API has the same two rules.
  const lockedBecause = (group: Group) => {
    // The API gives no key for a built-in group, and nobody can make another group named "User".
    if (group.is_builtin && group.name === 'User') {
      return 'Every account has this group.'
    }
    const hasAll = group.permissions.every((key) =>
      currentUser.permissions.includes(key),
    )
    return hasAll ? null : 'It has a permission that you do not have.'
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle className="pr-8 leading-snug wrap-anywhere">
          Groups of {user.display_name}
        </DialogTitle>
        <DialogDescription>
          A group decides what they may do in the whole app, on every board.
          Changes are saved at once.
        </DialogDescription>
      </DialogHeader>
      {/* While the question is open, the error shows there. */}
      {groupMutation.isError && !ownGroup && (
        <Alert variant="destructive">
          <AlertDescription>
            {authErrorMessage(groupMutation.error)}
          </AlertDescription>
        </Alert>
      )}
      {groupsQuery.isPending && <GroupsSkeleton />}
      {groupsQuery.isError && !groups && (
        <div className="space-y-2">
          <Alert variant="destructive">
            <AlertDescription>
              {authErrorMessage(groupsQuery.error)}
            </AlertDescription>
          </Alert>
          <Button
            variant="outline"
            onClick={() => void groupsQuery.refetch()}
            disabled={groupsQuery.isFetching}
          >
            {groupsQuery.isFetching ? 'Trying...' : 'Try again'}
          </Button>
        </div>
      )}
      {groups && (
        <ul className="divide-y">
          {groups.map((group) => {
            const reason = lockedBecause(group)
            const id = `group-${group.id}`
            return (
              <li key={group.id} className="flex items-center gap-3 py-3">
                <Checkbox
                  id={id}
                  checked={hasGroup(group)}
                  onCheckedChange={(checked) =>
                    changeGroup(group, checked === true)
                  }
                  disabled={reason !== null}
                  aria-describedby={reason ? `${id}-reason` : undefined}
                />
                <div className="min-w-0 wrap-anywhere">
                  <Label
                    htmlFor={id}
                    className={cn(
                      'text-base font-normal',
                      !reason && 'cursor-pointer',
                    )}
                  >
                    {group.name}
                  </Label>
                  {reason && (
                    <p
                      id={`${id}-reason`}
                      className="text-sm text-muted-foreground"
                    >
                      {reason}
                    </p>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
      )}

      <Dialog
        open={ownGroup !== null}
        onOpenChange={() => {
          setOwnGroup(null)
          groupMutation.reset()
        }}
      >
        <DialogContent size="small">
          {ownGroup && (
            <ConfirmContent
              title={`Take "${ownGroup.name}" away from yourself?`}
              action="Take away"
              onConfirm={() =>
                groupMutation.mutate({ group: ownGroup, give: false })
              }
              isPending={groupMutation.isPending}
              error={groupMutation.error}
            >
              You can lose access to the admin pages. Then only another admin
              can give the group back to you.
            </ConfirmContent>
          )}
        </DialogContent>
      </Dialog>
    </>
  )
}

function GroupsSkeleton() {
  return (
    <LoadingPlaceholder>
      <div className="divide-y">
        {Array.from({ length: SKELETON_ROWS }, (_, index) => (
          <div key={index} className="flex items-center gap-3 py-3">
            <Skeleton className="size-5 rounded-sm" />
            <Skeleton className="h-6 w-32" />
          </div>
        ))}
      </div>
    </LoadingPlaceholder>
  )
}
