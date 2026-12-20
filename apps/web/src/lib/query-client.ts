// TanStack Query keeps the data we got from the API, and handles loading, errors and retries.
import { QueryClient } from '@tanstack/react-query'

import { ApiError } from '@/lib/api-client'
import { useSessionStore } from '@/lib/session-store'

const MAX_RETRIES = 2
const HTTP_SERVER_ERROR = 500

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Try again only when the failure could be temporary (the server or the network).
      // A 401 or a 404 gives the same answer next time, so it is not retried.
      retry: (failureCount, error) => {
        const isTemporary =
          !(error instanceof ApiError) ||
          error.status === 0 ||
          error.status >= HTTP_SERVER_ERROR
        return isTemporary && failureCount < MAX_RETRIES
      },
    },
  },
})

// When the user logs out, or the session ends, forget everything we fetched, so the next
// person to use this browser never sees the previous user's data.
useSessionStore.subscribe((state, previous) => {
  if (previous.status === 'logged-in' && state.status !== 'logged-in') {
    queryClient.clear()
  }
})
