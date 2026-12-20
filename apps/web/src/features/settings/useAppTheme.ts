import { useSessionStore } from '@/lib/session-store'
import type { Theme } from '@/lib/theme'

import { useSettings } from './useSettings'

// The theme the app should be in now: the user's saved theme, or "same as the device" when
// nobody is logged in or the settings are not loaded yet.
export function useAppTheme(): Theme {
  const loggedIn = useSessionStore((state) => state.status === 'logged-in')
  const { data: settings } = useSettings()

  return loggedIn && settings ? settings.theme : 'system'
}
