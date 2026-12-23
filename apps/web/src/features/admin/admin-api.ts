// The calls of the admin pages.
import { apiFetch } from '@/lib/api-client'
import type { components } from '@/lib/api-types'

export type AdminUser = components['schemas']['AdminUserRead']
export type Group = components['schemas']['GroupRead']
export type Permission = components['schemas']['PermissionRead']
type GroupCreate = components['schemas']['GroupCreate']
type GroupUpdate = components['schemas']['GroupUpdate']
export type AdminBoard = components['schemas']['AdminBoardRead']
export type Activity = components['schemas']['ActivityRead']
export type ActivityEvent = components['schemas']['ActivityEvent']
type ActivityPage = components['schemas']['ActivityPage']
type AdminBoardPage = components['schemas']['AdminBoardPage']
type AdminUserPage = components['schemas']['AdminUserPage']

// The API refuses a longer search (docs/api.md).
export const SEARCH_MAX_LENGTH = 100

// Which changes to show. A filter that is missing is off.
export type ActivityFilters = {
  boardId?: string
  // The user who made the change.
  actorId?: string
  event?: ActivityEvent
}

export const adminKeys = {
  allUsers: ['admin', 'users'] as const,
  groups: ['admin', 'groups'] as const,
  permissions: ['admin', 'permissions'] as const,
  // Every search and group has its own list.
  users: (search: string, groupId: string | undefined) =>
    ['admin', 'users', search, groupId] as const,
  allBoards: ['admin', 'boards'] as const,
  boards: (search: string) => ['admin', 'boards', search] as const,
  activity: (filters: ActivityFilters) =>
    ['admin', 'activity', filters] as const,
}

// The newest accounts, or the ones older than the user `before` (FR-ADM-07).
// With a groupId, only the users who have that group.
export function getUsers(
  search: string,
  groupId: string | undefined,
  before: string | undefined,
  signal?: AbortSignal,
) {
  // URLSearchParams also makes special characters safe, like the + in some emails.
  const params = new URLSearchParams()
  if (search) params.set('search', search)
  if (groupId) params.set('group_id', groupId)
  if (before) params.set('before', before)
  return apiFetch<AdminUserPage>(`/admin/users?${params}`, { signal })
}

// The newest boards of everyone, or the ones older than the board `before` (FR-ADM-10).
export function getAllBoards(
  search: string,
  before: string | undefined,
  signal?: AbortSignal,
) {
  const params = new URLSearchParams()
  if (search) params.set('search', search)
  if (before) params.set('before', before)
  return apiFetch<AdminBoardPage>(`/admin/boards?${params}`, { signal })
}

// Changes the display name (FR-ADM-02).
export function renameUser(userId: string, displayName: string) {
  return apiFetch<AdminUser>(`/admin/users/${userId}`, {
    method: 'PATCH',
    body: { display_name: displayName },
  })
}

// Blocks the account. Nothing is deleted.
export function deactivateUser(userId: string) {
  return apiFetch<AdminUser>(`/admin/users/${userId}/deactivate`, {
    method: 'POST',
  })
}

// Lets the account in again.
export function activateUser(userId: string) {
  return apiFetch<AdminUser>(`/admin/users/${userId}/activate`, {
    method: 'POST',
  })
}

// Deletes the account for ever, at once: ask first.
export function deleteUser(userId: string) {
  return apiFetch<void>(`/admin/users/${userId}`, { method: 'DELETE' })
}

// Every permission group, built-in and custom, for a system and for a board.
export function getGroups(signal?: AbortSignal) {
  return apiFetch<Group[]>('/admin/groups', { signal })
}

// Every permission that exists, with a description to show.
export function getPermissions(signal?: AbortSignal) {
  return apiFetch<Permission[]>('/admin/permissions', { signal })
}

// Makes a custom group for the whole app (FR-ADM-03).
export function createGroup(group: GroupCreate) {
  return apiFetch<Group>('/admin/groups', { method: 'POST', body: group })
}

// Send only what should change. `permissions` is the whole new list, not what to add.
export function updateGroup(groupId: string, changes: GroupUpdate) {
  return apiFetch<Group>(`/admin/groups/${groupId}`, {
    method: 'PATCH',
    body: changes,
  })
}

// Refused (409) while somebody still has the group.
export function deleteGroup(groupId: string) {
  return apiFetch<void>(`/admin/groups/${groupId}`, { method: 'DELETE' })
}

// Gives a system group to a user, or takes it away (FR-ADM-04).
export function giveGroup(userId: string, groupId: string) {
  return apiFetch<void>(`/admin/users/${userId}/groups/${groupId}`, {
    method: 'PUT',
  })
}

export function takeGroup(userId: string, groupId: string) {
  return apiFetch<void>(`/admin/users/${userId}/groups/${groupId}`, {
    method: 'DELETE',
  })
}

// The newest changes, or the ones older than the change `before` (FR-ADM-09).
export function getActivity(
  filters: ActivityFilters,
  before: string | undefined,
  signal?: AbortSignal,
) {
  const params = new URLSearchParams()
  if (filters.boardId) params.set('board_id', filters.boardId)
  if (filters.actorId) params.set('actor_id', filters.actorId)
  if (filters.event) params.set('event', filters.event)
  if (before) params.set('before', before)
  return apiFetch<ActivityPage>(`/admin/activity?${params}`, { signal })
}
