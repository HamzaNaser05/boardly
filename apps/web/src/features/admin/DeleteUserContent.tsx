// What is inside the "Delete account?" question (FR-ADM-02). Deleting an account can delete
// several boards too, so the admin types the email first: one wrong click is not enough.
import { useState } from 'react'

import { ConfirmContent } from '@/components/ConfirmContent'
import { FormField } from '@/features/auth/FormField'

import { deleteUser, type AdminUser } from './admin-api'
import { useUserChange } from './useUserChange'

export function DeleteUserContent({
  user,
  onDeleted,
}: {
  user: AdminUser
  onDeleted: () => void
}) {
  const [typedEmail, setTypedEmail] = useState('')

  const deleteMutation = useUserChange({
    user,
    save: () => deleteUser(user.id),
    message: () => `The account of ${user.display_name} was deleted.`,
    onSaved: onDeleted,
  })

  return (
    <ConfirmContent
      title={`Delete the account of ${user.display_name}?`}
      action="Delete account"
      onConfirm={() => deleteMutation.mutate()}
      canConfirm={typedEmail.trim().toLowerCase() === user.email.toLowerCase()}
      isPending={deleteMutation.isPending}
      error={deleteMutation.error}
      field={
        <FormField
          id="confirm-email"
          label={`Type ${user.email} to confirm`}
          autoComplete="off"
          value={typedEmail}
          onChange={(event) => setTypedEmail(event.target.value)}
        />
      }
    >
      Boards they own pass to another member. Boards that nobody else is on are
      deleted, with all their lists and cards. This cannot be undone.{' '}
      {user.is_active && 'To only block the account, deactivate it instead.'}
    </ConfirmContent>
  )
}
