// Saves one change of a user, and then loads the list again. All the admin actions use it.
import { useMutation, useQueryClient } from '@tanstack/react-query'

import {
  CURRENT_USER_KEY,
  useCurrentUser,
} from '@/features/auth/useCurrentUser'
import { ApiError } from '@/lib/api-client'
import { notifyError, notifySuccess } from '@/lib/notify'

import { adminKeys, type AdminUser } from './admin-api'

const HTTP_NOT_FOUND = 404

export function useUserChange<Change = void>({
  user,
  save,
  message,
  onSaved,
}: {
  user: AdminUser
  save: (change: Change) => Promise<unknown>
  // What the toast says when it worked.
  message: (change: Change) => string
  onSaved?: () => void
}) {
  const queryClient = useQueryClient()
  const { data: currentUser } = useCurrentUser()

  const reload = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: adminKeys.allUsers }),
      // Your own name is in the header, and your groups decide what you may do.
      user.id === currentUser?.id &&
        queryClient.invalidateQueries({ queryKey: CURRENT_USER_KEY }),
    ])

  return useMutation({
    mutationFn: save,
    // Waits for the new list, so the old values do not come back for a moment.
    onSuccess: async (_, change) => {
      await reload()
      onSaved?.()
      notifySuccess(message(change))
    },
    onError: (error) => {
      // Another admin was faster: what we show is old. The row, with its window, can be gone
      // after loading, so the message is a toast.
      if (error instanceof ApiError && error.status === HTTP_NOT_FOUND) {
        notifyError(error.message)
        void reload()
      }
    },
  })
}
