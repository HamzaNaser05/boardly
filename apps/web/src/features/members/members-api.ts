// The calls that change who is on a board, and the invitations. Reading the members is in board-view-api.ts, because
// the board page needs them too.
import type { Member } from '@/features/board-view/board-view-api'
import { apiFetch } from '@/lib/api-client'
import type { components } from '@/lib/api-types'

// Every role except Owner: a board only gets a new Owner automatically (FR-BRD-06).
export type AssignableRole = components['schemas']['MemberUpdate']['role']
export type Invitation = components['schemas']['InvitationRead']
type InvitationCreate = components['schemas']['InvitationCreate']

// FR-COL-08.
export function changeRole(
  boardId: string,
  userId: string,
  role: AssignableRole,
) {
  return apiFetch<Member>(`/boards/${boardId}/members/${userId}`, {
    method: 'PATCH',
    body: { role },
  })
}

// Also unassigns them from every card of the board (FR-COL-09).
export function removeMember(boardId: string, userId: string) {
  return apiFetch<void>(`/boards/${boardId}/members/${userId}`, {
    method: 'DELETE',
  })
}

// The logged-in user leaves the board (FR-COL-10).
export function leaveBoard(boardId: string) {
  return apiFetch<void>(`/boards/${boardId}/members/me`, { method: 'DELETE' })
}

// The invitations that nobody has accepted yet, the newest first. Expired ones too (FR-COL-07).
export function getInvitations(boardId: string, signal?: AbortSignal) {
  return apiFetch<Invitation[]>(`/boards/${boardId}/invitations`, { signal })
}

// Emails the person a link (FR-COL-01). If they have an expired invitation, this replaces it.
export function sendInvitation(boardId: string, data: InvitationCreate) {
  return apiFetch<Invitation>(`/boards/${boardId}/invitations`, {
    method: 'POST',
    body: data,
  })
}

// The link in the email stops working (FR-COL-07).
export function revokeInvitation(boardId: string, invitationId: string) {
  return apiFetch<void>(`/boards/${boardId}/invitations/${invitationId}`, {
    method: 'DELETE',
  })
}

// The logged-in user joins the board. The token comes from the link in the email (FR-COL-05).
export function acceptInvitation(token: string) {
  return apiFetch<components['schemas']['InvitationAccepted']>(
    '/invitations/accept',
    { method: 'POST', body: { token } },
  )
}
