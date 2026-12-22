// The calls that load one board and change its lists. Each page uses these, never fetch directly.
import { apiFetch } from '@/lib/api-client'
import type { components } from '@/lib/api-types'

// One board, with what the logged-in user may do on it.
export type Board = components['schemas']['BoardDetail']
export type PermissionKey = components['schemas']['PermissionKey']
export type BoardList = components['schemas']['ListRead']
export type BoardCard = components['schemas']['CardRead']
export type Member = components['schemas']['MemberRead']
type ListCreate = components['schemas']['ListCreate']
type ListUpdate = components['schemas']['ListUpdate']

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

// The API puts the new list at the end of the board (FR-LST-01).
export function createList(boardId: string, data: ListCreate) {
  return apiFetch<BoardList>(`/boards/${boardId}/lists`, {
    method: 'POST',
    body: data,
  })
}

export function renameList(boardId: string, listId: string, data: ListUpdate) {
  return apiFetch<BoardList>(`/boards/${boardId}/lists/${listId}`, {
    method: 'PATCH',
    body: data,
  })
}

// Deletes the list and every card in it (FR-LST-03).
export function deleteList(boardId: string, listId: string) {
  return apiFetch<void>(`/boards/${boardId}/lists/${listId}`, {
    method: 'DELETE',
  })
}
