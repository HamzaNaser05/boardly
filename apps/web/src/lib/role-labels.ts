// The name of each board role, as the user sees it.
import type { components } from '@/lib/api-types'

export type BoardRole = components['schemas']['BoardRole']

// Typed as Record: a new role in the API is a TypeScript error here until it has a label.
export const ROLE_LABELS: Record<BoardRole, string> = {
  owner: 'Owner',
  admin: 'Admin',
  editor: 'Editor',
  viewer: 'Viewer',
}
