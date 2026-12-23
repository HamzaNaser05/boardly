// The invitations that nobody has accepted yet, in the Share window (FR-COL-07).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { MailIcon } from 'lucide-react'
import { useState } from 'react'

import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { authErrorMessage } from '@/features/auth/auth-errors'
import type { DateSettings } from '@/features/board-view/DueDate'
import { boardKeys } from '@/features/board-view/useBoardView'
import { dayIn, formatDay } from '@/lib/dates'
import { notifySuccess } from '@/lib/notify'
import { ROLE_LABELS } from '@/lib/role-labels'

import {
  getInvitations,
  revokeInvitation,
  type AssignableRole,
  type Invitation,
} from './members-api'
import { useSendInvitation } from './useSendInvitation'

type SharedProps = {
  boardId: string
  // The user may only revoke and send again invitations that offer one of these roles.
  roles: AssignableRole[]
  // Only verified users can send invitations (FR-COL-02).
  isVerified: boolean
  dateSettings: DateSettings
}

export function PendingInvitations(props: SharedProps) {
  // The error of the last "Revoke" or "Send again". Kept here and not in the row: the row is gone
  // if somebody else revoked the invitation first.
  const [error, setError] = useState<Error | null>(null)
  // Its key starts like the other parts of the board, so a live event loads it again too: when
  // someone accepts, they leave this list.
  const invitations = useQuery({
    queryKey: boardKeys.invitations(props.boardId),
    queryFn: ({ signal }) => getInvitations(props.boardId, signal),
  })

  return (
    <section aria-labelledby="pending-invitations" className="space-y-3">
      <h3
        id="pending-invitations"
        className="flex items-center gap-2 text-xl font-bold"
      >
        <MailIcon aria-hidden className="size-5" />
        Pending invitations
      </h3>
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{authErrorMessage(error)}</AlertDescription>
        </Alert>
      )}
      {invitations.data ? (
        <InvitationList
          {...props}
          invitations={invitations.data}
          onError={setError}
        />
      ) : invitations.isError ? (
        <Alert variant="destructive">
          <AlertDescription>
            {authErrorMessage(invitations.error)}
          </AlertDescription>
          <Button
            variant="outline"
            size="sm"
            className="mt-2 w-fit"
            onClick={() => void invitations.refetch()}
            disabled={invitations.isFetching}
          >
            {invitations.isFetching ? 'Trying...' : 'Try again'}
          </Button>
        </Alert>
      ) : (
        <LoadingPlaceholder>
          <Skeleton className="h-9 w-full" />
        </LoadingPlaceholder>
      )}
    </section>
  )
}

function InvitationList({
  invitations,
  ...rowProps
}: SharedProps & {
  invitations: Invitation[]
  onError: (error: Error | null) => void
}) {
  if (invitations.length === 0) {
    return <p className="text-muted-foreground">Nobody is waiting.</p>
  }
  return (
    <ul aria-labelledby="pending-invitations" className="divide-y">
      {invitations.map((invitation) => (
        <InvitationRow
          key={invitation.id}
          invitation={invitation}
          {...rowProps}
        />
      ))}
    </ul>
  )
}

function InvitationRow({
  invitation,
  boardId,
  roles,
  isVerified,
  dateSettings,
  onError,
}: SharedProps & {
  invitation: Invitation
  onError: (error: Error | null) => void
}) {
  const queryClient = useQueryClient()
  const { email, invited_by_name: sender } = invitation
  // Undefined: it offers a role that this user may not give, so there are no buttons.
  const role = roles.find((item) => item === invitation.role)

  const revokeMutation = useMutation({
    mutationFn: () => revokeInvitation(boardId, invitation.id),
    onMutate: () => onError(null),
    onSuccess: () => notifySuccess(`Invitation for ${email} revoked.`),
    onError,
    // After an error too: maybe it was accepted or revoked a moment ago. Waits for the new list,
    // so the button cannot be pressed again in between.
    onSettled: () =>
      queryClient.invalidateQueries({
        queryKey: boardKeys.invitations(boardId),
      }),
  })
  const sendMutation = useSendInvitation(boardId)
  const isBusy = revokeMutation.isPending || sendMutation.isPending

  const sendAgain = (sameRole: AssignableRole) => {
    onError(null)
    sendMutation.mutate({ email, role: sameRole }, { onError })
  }

  const expiryDay = formatDay(
    dayIn(dateSettings.time_zone, new Date(invitation.expires_at)),
    dateSettings.date_format,
  )

  return (
    <li className="space-y-2 py-4">
      <div className="flex items-start gap-3">
        <div className="min-w-0 grow">
          <p className="wrap-anywhere">{email}</p>
          <p className="text-muted-foreground wrap-anywhere">
            {sender && <>Invited by {sender}. </>}
            {invitation.is_expired ? 'Expired on' : 'Expires on'} {expiryDay}.
          </p>
        </div>
        {invitation.is_expired && (
          <Badge variant="destructive" className="shrink-0">
            Expired
          </Badge>
        )}
        <Badge className="shrink-0">{ROLE_LABELS[invitation.role]}</Badge>
      </div>
      {role && (
        <div className="flex gap-2">
          {invitation.is_expired && isVerified && (
            <Button
              variant="outline"
              size="sm"
              aria-label={`Send again to ${email}`}
              onClick={() => sendAgain(role)}
              disabled={isBusy}
            >
              {sendMutation.isPending ? 'Sending...' : 'Send again'}
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            aria-label={`Revoke the invitation for ${email}`}
            onClick={() => revokeMutation.mutate()}
            disabled={isBusy}
          >
            {revokeMutation.isPending ? 'Revoking...' : 'Revoke'}
          </Button>
        </div>
      )}
    </li>
  )
}
