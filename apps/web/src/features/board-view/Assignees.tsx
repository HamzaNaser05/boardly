// Who is assigned to a card, in the card window, and the menu to change it (FR-CRD-06).
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { UserAvatar } from '@/components/UserAvatar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { notifySuccess } from '@/lib/notify'

import { setAssigned, type BoardCard, type Member } from './board-view-api'
import { boardKeys } from './useBoardView'

export function Assignees({
  card,
  members,
  canChange,
}: {
  card: BoardCard
  // Only members of the board can be assigned.
  members: Member[]
  canChange: boolean
}) {
  const queryClient = useQueryClient()

  // Each click is saved at once, so there is no Save button.
  const assignMutation = useMutation({
    mutationFn: (change: { userId: string; isAssigned: boolean }) =>
      setAssigned(card.board_id, card.id, change.userId, change.isAssigned),
    onSuccess: async (_, { userId, isAssigned }) => {
      await queryClient.invalidateQueries({
        queryKey: boardKeys.cards(card.board_id),
      })
      const name = members.find((member) => member.id === userId)?.display_name
      notifySuccess(
        isAssigned ? `Assigned to ${name}.` : `No longer assigned to ${name}.`,
      )
    },
  })

  const assignedIds = card.assignees.map((user) => user.id)

  return (
    <div className="space-y-2">
      {card.assignees.length > 0 ? (
        <ul className="space-y-2">
          {card.assignees.map((user) => (
            <li key={user.id} className="flex items-center gap-2">
              <AvatarAndName name={user.display_name} />
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted-foreground">Nobody</p>
      )}
      {assignMutation.isError && (
        <Alert variant="destructive">
          <AlertDescription>
            {authErrorMessage(assignMutation.error)}
          </AlertDescription>
        </Alert>
      )}
      {canChange && (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" className="cursor-pointer">
              Assign people
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            align="start"
            className="max-h-72 w-60 overflow-y-auto"
          >
            {members.map((member) => (
              <DropdownMenuCheckboxItem
                key={member.id}
                // Typing the first letters of a name jumps to it.
                textValue={member.display_name}
                checked={assignedIds.includes(member.id)}
                onCheckedChange={(isAssigned) =>
                  assignMutation.mutate({ userId: member.id, isAssigned })
                }
                // Keep the menu open, so several people can be chosen.
                onSelect={(event) => event.preventDefault()}
              >
                <AvatarAndName name={member.display_name} />
              </DropdownMenuCheckboxItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </div>
  )
}

function AvatarAndName({ name }: { name: string }) {
  return (
    <>
      {/* The name is written next to it, so screen readers skip the circle. */}
      <span aria-hidden>
        <UserAvatar name={name} size="sm" />
      </span>
      <span className="min-w-0 wrap-anywhere">{name}</span>
    </>
  )
}
