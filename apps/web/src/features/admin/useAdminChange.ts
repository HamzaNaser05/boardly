// Saves one change, and then loads what is on the page again. All the admin actions use it.
import {
  useMutation,
  useQueryClient,
  type QueryKey,
} from '@tanstack/react-query'

import { ApiError } from '@/lib/api-client'
import { notifyError, notifySuccess } from '@/lib/notify'

const HTTP_NOT_FOUND = 404

export function useAdminChange<Change = void>({
  save,
  message,
  onSaved,
  reloadKeys,
}: {
  save: (change: Change) => Promise<unknown>
  // What the toast says when it worked.
  message: (change: Change) => string
  onSaved?: () => void
  // What is old after this change.
  reloadKeys: QueryKey[]
}) {
  const queryClient = useQueryClient()

  const reload = () =>
    Promise.all(
      reloadKeys.map((queryKey) => queryClient.invalidateQueries({ queryKey })),
    )

  return useMutation({
    mutationFn: save,
    // Waits for the new data, so the old values do not come back for a moment.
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
