// The board calls to the API. Each page uses these, never fetch directly.
import { apiFetch } from '@/lib/api-client'
import type { components } from '@/lib/api-types'

// A board on the dashboard, with the logged-in user's role on it.
export type BoardListItem = components['schemas']['BoardListItem']
export type BoardRole = components['schemas']['BoardRole']
type Board = components['schemas']['BoardRead']
type BoardCreate = components['schemas']['BoardCreate']

// GET /boards: the boards the user owns or is a member of (FR-BRD-02).
export function getMyBoards(signal?: AbortSignal): Promise<BoardListItem[]> {
  return apiFetch<BoardListItem[]>('/boards', { signal })
}

// POST /boards: the creator becomes the Owner (FR-BRD-01).
export function createBoard(data: BoardCreate): Promise<Board> {
  return apiFetch<Board>('/boards', { method: 'POST', body: data })
}
