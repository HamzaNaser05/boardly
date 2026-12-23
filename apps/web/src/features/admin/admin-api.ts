// The calls of the admin pages.
import { apiFetch } from '@/lib/api-client'
import type { components } from '@/lib/api-types'

export type AdminUser = components['schemas']['AdminUserRead']
type AdminUserPage = components['schemas']['AdminUserPage']

// The API refuses a longer search (docs/api.md).
export const SEARCH_MAX_LENGTH = 100

export const adminKeys = {
  // Every search has its own list.
  users: (search: string) => ['admin', 'users', search] as const,
}

// The newest accounts, or the ones older than the user `before` (FR-ADM-07).
export function getUsers(
  search: string,
  before: string | undefined,
  signal?: AbortSignal,
) {
  // URLSearchParams also makes special characters safe, like the + in some emails.
  const params = new URLSearchParams()
  if (search) params.set('search', search)
  if (before) params.set('before', before)
  return apiFetch<AdminUserPage>(`/admin/users?${params}`, { signal })
}
