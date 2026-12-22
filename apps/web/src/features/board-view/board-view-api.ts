// The calls that load and change one board, its lists and its cards. Each page uses these, never fetch directly.
import { apiFetch } from '@/lib/api-client'
import type { components } from '@/lib/api-types'

// One board, with what the logged-in user may do on it.
export type Board = components['schemas']['BoardDetail']
export type PermissionKey = components['schemas']['PermissionKey']
export type BoardList = components['schemas']['ListRead']
export type BoardCard = components['schemas']['CardRead']
export type Member = components['schemas']['MemberRead']
type BoardUpdate = components['schemas']['BoardUpdate']
type ListCreate = components['schemas']['ListCreate']
type ListUpdate = components['schemas']['ListUpdate']
type ListMoveBody = components['schemas']['ListMove']
type CardCreate = components['schemas']['CardCreate']
type CardUpdate = components['schemas']['CardUpdate']
type CardMoveBody = components['schemas']['CardMove']
// What an edit of a card changes. The version is sent next to it.
export type CardChanges = Omit<CardUpdate, 'version'>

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

// Changes the title and description (FR-BRD-03).
export function updateBoard(boardId: string, data: BoardUpdate) {
  return apiFetch<components['schemas']['BoardRead']>(`/boards/${boardId}`, {
    method: 'PATCH',
    body: data,
  })
}

// Deletes the board with its lists and cards (FR-BRD-04).
export function deleteBoard(boardId: string) {
  return apiFetch<void>(`/boards/${boardId}`, { method: 'DELETE' })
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

// Puts the list right after another one, or first (FR-LST-04). 409 if the list to go after is no
// longer on the board.
export function saveListMove(
  boardId: string,
  listId: string,
  data: ListMoveBody,
) {
  return apiFetch<BoardList>(`/boards/${boardId}/lists/${listId}/move`, {
    method: 'POST',
    body: data,
  })
}

// Deletes the list and every card in it (FR-LST-03).
export function deleteList(boardId: string, listId: string) {
  return apiFetch<void>(`/boards/${boardId}/lists/${listId}`, {
    method: 'DELETE',
  })
}

// The API puts the new card at the end of the list (FR-CRD-01).
export function createCard(boardId: string, listId: string, data: CardCreate) {
  return apiFetch<BoardCard>(`/boards/${boardId}/lists/${listId}/cards`, {
    method: 'POST',
    body: data,
  })
}

// Changes only the fields that are sent. 409 if the card is newer than `version` (FR-CRD-08).
export function updateCard(boardId: string, cardId: string, data: CardUpdate) {
  return apiFetch<BoardCard>(`/boards/${boardId}/cards/${cardId}`, {
    method: 'PATCH',
    body: data,
  })
}

// Moves the card in its list or to another list of the board (FR-RT-01). 409 if the card is newer
// than `version`, or if the card to go after is no longer in that list.
export function saveCardMove(
  boardId: string,
  cardId: string,
  data: CardMoveBody,
) {
  return apiFetch<BoardCard>(`/boards/${boardId}/cards/${cardId}/move`, {
    method: 'POST',
    body: data,
  })
}

// Deletes the card (FR-CRD-07).
export function deleteCard(boardId: string, cardId: string) {
  return apiFetch<void>(`/boards/${boardId}/cards/${cardId}`, {
    method: 'DELETE',
  })
}

// Assigns a board member to the card, or removes them from it (FR-CRD-06). Doing the same one
// twice changes nothing, and neither changes the card's version.
export function setAssigned(
  boardId: string,
  cardId: string,
  userId: string,
  isAssigned: boolean,
) {
  return apiFetch<unknown>(
    `/boards/${boardId}/cards/${cardId}/assignees/${userId}`,
    { method: isAssigned ? 'PUT' : 'DELETE' },
  )
}
