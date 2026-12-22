// One person in the members window: name, role, and what the user may do with them (FR-COL-08).
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { UserMinusIcon } from 'lucide-react'
import { useState } from 'react'

import { UserAvatar } from '@/components/UserAvatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import type { Board, Member } from '@/features/board-view/board-view-api'
import { boardKeys, leavePageKey } from '@/features/board-view/useBoardView'
import { useLeavePage } from '@/features/board-view/useLeavePage'
import { notifySuccess } from '@/lib/notify'
import { ROLE_LABELS } from '@/lib/role-labels'

import { ConfirmContent } from './ConfirmContent'
import type { MemberActions } from './member-rules'
import { changeRole, removeMember, type AssignableRole } from './members-api'

const NEW_OWNER_TEXT =
  'The board will get a new Owner: the Admin who has been on it the longest. If there is no Admin, it will be an Editor, then a Viewer.'

export function MemberRow({
  member,
  board,
  actions,
  isCurrentUser,
  isAlone,
  onError,
}: {
  member: Member
  board: Board
  actions: MemberActions
  isCurrentUser: boolean
  // Nobody else is on the board.
  isAlone: boolean
  // A role change has no dialog of its own, so the window shows its error. null: no error.
  onError: (error: Error | null) => void
}) {
  // The question that is open now. For "demote" we remember the role that was chosen.
  const [question, setQuestion] = useState<'remove' | AssignableRole | null>(
    null,
  )
  const queryClient = useQueryClient()
  const leavePage = useLeavePage(board.id)

  const name = member.display_name
  const isOwner = member.role === 'owner'
  const deletesBoard = isOwner && isAlone

  // A new Owner changes the board too, and a removed member is gone from the cards.
  const reload = () =>
    queryClient.invalidateQueries({ queryKey: boardKeys.all(board.id) })

  const roleMutation = useMutation({
    mutationFn: (role: AssignableRole) => changeRole(board.id, member.id, role),
    // Waits for the new list, so the old role does not come back for a moment.
    onSuccess: async (_, role) => {
      await reload()
      notifySuccess(`${name} is now ${ROLE_LABELS[role]}.`)
      setQuestion(null)
    },
  })

  const removeMutation = useMutation({
    // Only when it deletes the board: then this page has to go, and it was the user's choice.
    mutationKey: deletesBoard ? leavePageKey(board.id) : undefined,
    mutationFn: () => removeMember(board.id, member.id),
    onSuccess: async () => {
      if (deletesBoard) {
        await leavePage()
        notifySuccess('Board deleted.')
        return
      }
      await reload()
      notifySuccess(`${name} was removed.`)
    },
  })

  const chooseRole = (role: AssignableRole) => {
    onError(null)
    // Another role for the Owner gives the board to somebody else, so ask first.
    if (isOwner) setQuestion(role)
    else roleMutation.mutate(role, { onError })
  }

  const closeQuestion = () => {
    setQuestion(null)
    roleMutation.reset()
    removeMutation.reset()
  }

  // While it is being saved, show the new role. If the API refuses, the old one is back.
  const shownRole = roleMutation.isPending
    ? roleMutation.variables
    : member.role

  return (
    <li className="flex items-center gap-3">
      {/* The name is written next to it, so screen readers skip the circle. */}
      <span aria-hidden>
        <UserAvatar name={name} />
      </span>
      <span className="min-w-0 grow wrap-anywhere">
        {name}
        {isCurrentUser && <span className="text-muted-foreground"> (you)</span>}
      </span>

      {actions.roles.length > 0 ? (
        <Select
          value={shownRole}
          onValueChange={(role) => chooseRole(role as AssignableRole)}
          disabled={roleMutation.isPending}
        >
          <SelectTrigger
            size="sm"
            className="w-24 shrink-0"
            aria-label={`Role of ${name}`}
          >
            <SelectValue>{ROLE_LABELS[shownRole]}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            {actions.roles.map((role) => (
              <SelectItem key={role} value={role}>
                {ROLE_LABELS[role]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      ) : (
        <Badge className="shrink-0">{ROLE_LABELS[member.role]}</Badge>
      )}

      {actions.canRemove && (
        <Button
          variant="ghost"
          size="icon-sm"
          className="shrink-0 cursor-pointer"
          aria-label={`Remove ${name}`}
          title="Remove from board"
          onClick={() => setQuestion('remove')}
        >
          <UserMinusIcon aria-hidden />
        </Button>
      )}

      <Dialog open={question !== null} onOpenChange={closeQuestion}>
        <DialogContent
          // Focus the question itself and not its first button. Otherwise the Enter key that
          // chose a role in the dropdown would also press "Cancel".
          onOpenAutoFocus={(event) => {
            event.preventDefault()
            if (event.currentTarget instanceof HTMLElement)
              event.currentTarget.focus()
          }}
        >
          {question === 'remove' ? (
            <ConfirmContent
              title={
                deletesBoard
                  ? `Remove ${name} and delete the board?`
                  : `Remove ${name}?`
              }
              action={deletesBoard ? 'Remove and delete board' : 'Remove'}
              onConfirm={() => removeMutation.mutate()}
              isPending={removeMutation.isPending}
              error={removeMutation.error}
            >
              {deletesBoard ? (
                <>
                  Nobody else is on this board, so "{board.title}" will be
                  deleted with all its lists and cards. This cannot be undone.
                </>
              ) : (
                <>
                  They will lose access to this board and be unassigned from its
                  cards. {isOwner && NEW_OWNER_TEXT}
                </>
              )}
            </ConfirmContent>
          ) : (
            question && (
              <ConfirmContent
                title={`Make ${name} ${ROLE_LABELS[question]}?`}
                action="Change Owner"
                onConfirm={() => roleMutation.mutate(question)}
                isPending={roleMutation.isPending}
                error={roleMutation.error}
              >
                {name} is the Owner now. {NEW_OWNER_TEXT}
              </ConfirmContent>
            )
          )}
        </DialogContent>
      </Dialog>
    </li>
  )
}
