// The calls that load one board. Each page uses these, never fetch directly.
import { apiFetch } from '@/lib/api-client'
import type { components } from '@/lib/api-types'

export type Board = components['schemas']['BoardRead']
export type BoardList = components['schemas']['ListRead']
export type BoardCard = components['schemas']['CardRead']
export type Member = components['schemas']['MemberRead']

export function getBoard(boardId: string, signal?: AbortSignal) {
  return apiFetch<Board>(`/boards/${boardId}`, { signal })
}

// The lists of the board, already in order.
export function getLists(boardId: string, signal?: AbortSignal) {
  return apiFetch<BoardList[]>(`/boards/${boardId}/lists`, { signal })
}

// The cards of ALL the lists in one answer, already in order.
export function getCards(boardId: string, signal?: AbortSignal) {
  return apiFetch<BoardCard[]>(`/boards/${boardId}/cards`, { signal })
}

export function getMembers(boardId: string, signal?: AbortSignal) {
  return apiFetch<Member[]>(`/boards/${boardId}/members`, { signal })
}
