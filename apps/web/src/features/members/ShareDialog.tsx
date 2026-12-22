// The "Share" button in the board header, and the window it opens: invite people by email, and the
// invitations that nobody has accepted yet (FR-COL-01, FR-COL-02, FR-COL-07).
import { UserPlusIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import type { Board } from '@/features/board-view/board-view-api'
import type { DateSettings } from '@/features/board-view/DueDate'
import { isInToast } from '@/lib/notify'

import { InviteForm } from './InviteForm'
import { rolesToGive } from './member-rules'
import { PendingInvitations } from './PendingInvitations'

export function ShareDialog({
  board,
  dateSettings,
}: {
  board: Board
  dateSettings: DateSettings
}) {
  const { data: user } = useCurrentUser()
  const roles = rolesToGive(board)
  // Only for people who can invite.
  if (!user || roles.length === 0) return null

  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button size="sm" className="cursor-pointer">
          <UserPlusIcon aria-hidden />
          Share
        </Button>
      </DialogTrigger>
      {/* The keyboard focus goes to the first field, so the user can type an email at once. */}
      <DialogContent
        // Never taller than the screen: then the part under the title scrolls.
        className="flex max-h-[85vh] flex-col sm:max-w-xl"
        // Closing a toast is also a click outside, and must not close the window.
        onInteractOutside={(event) => {
          if (isInToast(event.target)) event.preventDefault()
        }}
      >
        <DialogHeader>
          <DialogTitle>Share board</DialogTitle>
          <DialogDescription>
            Invite people by email. They join when they accept.
          </DialogDescription>
        </DialogHeader>
        {/* The negative margin and the padding leave room for the focus rings, which the
            scrolling area would cut off. */}
        <div className="-mx-2 min-h-0 space-y-6 overflow-y-auto p-2">
          <InviteForm
            boardId={board.id}
            roles={roles}
            isVerified={user.is_verified}
          />
          <PendingInvitations
            boardId={board.id}
            roles={roles}
            isVerified={user.is_verified}
            dateSettings={dateSettings}
          />
        </div>
      </DialogContent>
    </Dialog>
  )
}
