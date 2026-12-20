import { useQuery } from '@tanstack/react-query'

import { useSessionStore } from '@/lib/session-store'

import { getSettings } from './settings-api'

export const SETTINGS_KEY = ['settings'] as const

// The logged-in user's settings, from GET /users/me/settings.
export function useSettings() {
  // Nobody to ask for when the user is not logged in (e.g. on the log-in page).
  const loggedIn = useSessionStore((state) => state.status === 'logged-in')

  return useQuery({
    queryKey: SETTINGS_KEY,
    queryFn: ({ signal }) => getSettings(signal),
    enabled: loggedIn,
  })
}
