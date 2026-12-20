// The settings and profile calls to the API. Each page uses these, never fetch directly.
import { apiFetch } from '@/lib/api-client'
import type { User } from '@/features/auth/useCurrentUser'

import type { Settings, SettingsChanges } from './settings-options'

// GET /users/me/settings: all four settings, with the default for any the user never set.
export function getSettings(signal?: AbortSignal): Promise<Settings> {
  return apiFetch<Settings>('/users/me/settings', { signal })
}

// PATCH /users/me/settings: send only the keys that changed. The answer holds all settings.
export function updateSettings(changes: SettingsChanges): Promise<Settings> {
  return apiFetch<Settings>('/users/me/settings', {
    method: 'PATCH',
    body: changes,
  })
}

// PATCH /users/me: changes the display name (FR-AUTH-12). The answer is the updated user.
export function updateDisplayName(displayName: string): Promise<User> {
  return apiFetch<User>('/users/me', {
    method: 'PATCH',
    body: { display_name: displayName },
  })
}
