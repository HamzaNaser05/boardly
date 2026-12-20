// TanStack Query keeps the data we got from the API, and handles loading, errors and retries.
import { QueryClient } from '@tanstack/react-query'

import { ApiError } from '@/lib/api-client'

const MAX_RETRIES = 2

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Try again only when the failure could be temporary (the server or the network).
      // A 401 or a 404 gives the same answer next time, so it is not retried.
      retry: (failureCount, error) => {
        const isTemporary =
          !(error instanceof ApiError) ||
          error.status === 0 ||
          error.status >= 500
        return isTemporary && failureCount < MAX_RETRIES
      },
    },
  },
})
