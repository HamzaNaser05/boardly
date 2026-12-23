import { useQuery } from '@tanstack/react-query'

import { apiFetch } from '@/lib/api-client'
import type { components } from '@/lib/api-types'

// The type comes from the API's own schema (src/lib/api-types.ts, generated).
export type User = components['schemas']['CurrentUserRead']

export const CURRENT_USER_KEY = ['current-user'] as const

// The logged-in user, from GET /users/me.
export function useCurrentUser() {
  return useQuery({
    queryKey: CURRENT_USER_KEY,
    queryFn: ({ signal }) => apiFetch<User>('/users/me', { signal }),
  })
}
