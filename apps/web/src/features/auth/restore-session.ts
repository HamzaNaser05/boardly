import { refreshSession } from '@/lib/api-client'
import { endSession } from '@/lib/session-store'

// Runs once when the app starts. A reload empties the memory, so the access token is gone.
// The refresh cookie may still be good: we ask the API for a new access token (FR-AUTH-04).
// After this, the status is "logged-in" or "logged-out", never "loading".
export async function restoreSession(): Promise<void> {
  try {
    await refreshSession()
  } catch {
    // The server could not be reached. We cannot prove the user is logged in, so the
    // log-in page is shown. Logging in again works as soon as the server is back.
    endSession()
  }
}
