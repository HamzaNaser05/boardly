// What is inside the "Deactivate?" question (FR-ADM-02).
import { ConfirmContent } from '@/components/ConfirmContent'

import { deactivateUser, type AdminUser } from './admin-api'
import { useUserChange } from './useUserChange'

export function DeactivateUserContent({
  user,
  onSaved,
}: {
  user: AdminUser
  onSaved: () => void
}) {
  const deactivateMutation = useUserChange({
    user,
    save: () => deactivateUser(user.id),
    message: () => `${user.display_name} was deactivated.`,
    onSaved,
  })

  return (
    <ConfirmContent
      title={`Deactivate ${user.display_name}?`}
      action="Deactivate"
      onConfirm={() => deactivateMutation.mutate()}
      isPending={deactivateMutation.isPending}
      error={deactivateMutation.error}
    >
      {user.email} will be logged out, and cannot log in until the account is
      activated again. Their boards, cards and comments stay.
    </ConfirmContent>
  )
}
