// The circles with the members in the board header, and the window they open: who is on the
// board, their roles, and removing or leaving (FR-COL-08 to FR-COL-10).
import { useState } from 'react'

import { UserAvatar } from '@/components/UserAvatar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { AvatarGroup, AvatarGroupCount } from '@/components/ui/avatar'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import type { Board, Member } from '@/features/board-view/board-view-api'
import { isInToast } from '@/lib/notify'

import { LeaveBoard } from './LeaveBoard'
import { actionsFor, canLeave } from './member-rules'
import { MemberRow } from './MemberRow'

const MAX_AVATARS = 5

export function MembersDialog({
  board,
  members,
}: {
  board: Board
  members: Member[]
}) {
  return (
    <Dialog>
      <DialogTrigger
        aria-label={`Members (${members.length})`}
        className="shrink-0 cursor-pointer rounded-full outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <MemberAvatars members={members} />
      </DialogTrigger>
      <DialogContent
        // Closing a toast is also a click outside, and must not close the window.
        onInteractOutside={(event) => {
          if (isInToast(event.target)) event.preventDefault()
        }}
      >
        {/* Closing the window removes this, so an old error is gone the next time. */}
        <MembersContent board={board} members={members} />
      </DialogContent>
    </Dialog>
  )
}

function MembersContent({
  board,
  members,
}: {
  board: Board
  members: Member[]
}) {
  // The error of the last role change.
  const [error, setError] = useState<Error | null>(null)
  const { data: user } = useCurrentUser()

  return (
    <>
      <DialogHeader>
        <DialogTitle>Members</DialogTitle>
        <DialogDescription>
          The people who can open this board.
        </DialogDescription>
      </DialogHeader>
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{authErrorMessage(error)}</AlertDescription>
        </Alert>
      )}
      {/* The negative margin and the padding leave room for the focus rings, which the
            scrolling area would cut off. */}
      <ul className="-mx-2 max-h-[50vh] space-y-3 overflow-y-auto p-2">
        {user &&
          members.map((member) => (
            <MemberRow
              key={member.id}
              member={member}
              board={board}
              actions={actionsFor(member, members, board, user.id)}
              isCurrentUser={member.id === user.id}
              isAlone={members.length === 1}
              onError={setError}
            />
          ))}
      </ul>
      {user && canLeave(members, user.id) && (
        <DialogFooter>
          <LeaveBoard board={board} />
        </DialogFooter>
      )}
    </>
  )
}

// The first members (the Owner comes first) and how many more there are.
function MemberAvatars({ members }: { members: Member[] }) {
  const hidden = members.length - MAX_AVATARS
  return (
    <AvatarGroup>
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
