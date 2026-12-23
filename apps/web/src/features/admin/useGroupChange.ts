// A change of a permission group (see useAdminChange).
import { CURRENT_USER_KEY } from '@/features/auth/useCurrentUser'

import { adminKeys } from './admin-api'
import { useAdminChange } from './useAdminChange'

export function useGroupChange<Change = void>(options: {
  save: (change: Change) => Promise<unknown>
  message: (change: Change) => string
  onSaved?: () => void
}) {
  return useAdminChange({
    ...options,
    reloadKeys: [
      adminKeys.groups,
      // The name of the group is next to the users who have it.
      adminKeys.allUsers,
      // You can be in this group yourself, and then you may do more or less now.
      CURRENT_USER_KEY,
    ],
  })
}
