// Invites someone to the board by email (FR-COL-01, FR-COL-02), in the Share window.
import { zodResolver } from '@hookform/resolvers/zod'
import { Controller, useForm } from 'react-hook-form'
import { Link } from 'react-router'

import { OptionSelect } from '@/components/OptionSelect'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { FormField } from '@/features/auth/FormField'
import { ROLE_LABELS } from '@/lib/role-labels'

import { inviteSchema, type InviteValues } from './invite-schema'
import type { AssignableRole } from './members-api'
import { useSendInvitation } from './useSendInvitation'

export function InviteForm({
  boardId,
  roles,
  isVerified,
}: {
  boardId: string
  // The roles the user may offer.
  roles: AssignableRole[]
  isVerified: boolean
}) {
  const {
    control,
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<InviteValues>({
    resolver: zodResolver(inviteSchema),
    // The role with the fewest permissions, so nobody gets more by accident.
    defaultValues: { email: '', role: 'viewer' },
  })
  const sendMutation = useSendInvitation(boardId)

  if (!isVerified) {
    return (
      <p className="text-muted-foreground">
        To invite people, verify your email first.{' '}
        <Link
          to="/settings"
          className="font-semibold text-foreground underline"
        >
          Verify account
        </Link>
      </p>
    )
  }

  return (
    <form
      noValidate
      aria-label="Invite someone"
      onSubmit={(event) => {
        // Enter also submits while the last one is still being sent.
        if (sendMutation.isPending) {
          event.preventDefault()
          return
        }
        // Empty the form for the next person.
        void handleSubmit((values) =>
          sendMutation.mutate(values, { onSuccess: () => reset() }),
        )(event)
      }}
      className="space-y-4"
    >
      {sendMutation.isError && (
        <Alert variant="destructive">
          <AlertDescription>
            {authErrorMessage(sendMutation.error)}
          </AlertDescription>
        </Alert>
      )}
      {/* One row. On a phone, the button goes under the fields. */}
      <div className="flex flex-wrap items-start gap-3 sm:flex-nowrap">
        <div className="min-w-0 flex-1">
          <FormField
            id="invite-email"
            label="Invite by email"
            type="email"
            autoComplete="off"
            error={errors.email?.message}
            {...register('email')}
          />
        </div>
        <Controller
          control={control}
          name="role"
          render={({ field }) => (
            <OptionSelect
              id="invite-role"
              label="Role"
              value={field.value}
              options={roles.map((role) => [role, ROLE_LABELS[role]])}
              onChange={field.onChange}
              className="w-28 sm:w-28"
            />
          )}
        />
        <Button
          type="submit"
          // Lines up with the fields, which have a label above them.
          className="w-full sm:mt-5.5 sm:w-auto"
          disabled={sendMutation.isPending}
        >
          {sendMutation.isPending ? 'Sending...' : 'Send invitation'}
        </Button>
      </div>
    </form>
  )
}
