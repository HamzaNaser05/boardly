// A change of one user (see useAdminChange).
import {
  CURRENT_USER_KEY,
  useCurrentUser,
} from '@/features/auth/useCurrentUser'

import { adminKeys, type AdminUser } from './admin-api'
import { useAdminChange } from './useAdminChange'

export function useUserChange<Change = void>({
  user,
  ...options
}: {
  user: AdminUser
  save: (change: Change) => Promise<unknown>
  message: (change: Change) => string
  onSaved?: () => void
}) {
  const { data: currentUser } = useCurrentUser()

  return useAdminChange({
    ...options,
    // Your own name is in the header, and your groups decide what you may do.
    reloadKeys:
      user.id === currentUser?.id
        ? [adminKeys.allUsers, CURRENT_USER_KEY]
        : [adminKeys.allUsers],
  })
}
