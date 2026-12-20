// Puts the session back to how the app starts, so a test does not see the one before it.
import { useSessionStore } from '@/lib/session-store'

export function resetSession() {
  useSessionStore.setState({ status: 'loading', accessToken: null })
}
