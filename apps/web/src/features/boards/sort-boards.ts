// Puts the boards in the order the user chose in Settings ("Sort my boards by", FR-SET-02).
import type { Settings } from '@/features/settings/settings-options'

import type { BoardListItem } from './boards-api'

type Compare = (a: BoardListItem, b: BoardListItem) => number

// One rule for each choice. Typed as Record: a new choice in the API is a TypeScript error
// here until it has a rule.
const COMPARE: Record<Settings['dashboard_sort'], Compare> = {
  // For now "activity" is the last change of the board itself (its title or description).
  last_activity: (a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at),
  // "base" ignores capitals, and numeric puts "Sprint 2" before "Sprint 10".
  name: (a, b) =>
    a.title.localeCompare(b.title, 'en', {
      sensitivity: 'base',
      numeric: true,
    }),
  // Newest first.
  created: (a, b) => Date.parse(b.created_at) - Date.parse(a.created_at),
}

// Returns a new array: the list in the TanStack Query cache must not be changed.
export function sortBoards(
  boards: BoardListItem[],
  sort: Settings['dashboard_sort'],
): BoardListItem[] {
  return [...boards].sort(COMPARE[sort])
}
