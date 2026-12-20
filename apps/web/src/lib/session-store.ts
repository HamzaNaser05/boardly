// Who is logged in right now, kept in memory while the page is open.
//
// - The access token (the 15-minute login pass) lives only here (NFR-SEC-02). It is never put in
//   localStorage or a cookie, because a script injected into the page could read those.
// - The status tells the pages what to show: "loading" while the app asks the API
//   if the refresh cookie is still good, then "logged-in" or "logged-out".
// - It is a Zustand store, so a page that reads it redraws by itself when it changes
//   (for example after log-out). Code that is not a React component uses the functions below.
import { create } from 'zustand'

export type SessionStatus = 'loading' | 'logged-in' | 'logged-out'

type SessionState = {
  status: SessionStatus
  accessToken: string | null
}

export const useSessionStore = create<SessionState>(() => ({
  status: 'loading',
  accessToken: null,
}))

export function getAccessToken(): string | null {
  return useSessionStore.getState().accessToken
}

// Log-in, sign-up or a successful refresh gave us a token.
export function startSession(accessToken: string) {
  useSessionStore.setState({ status: 'logged-in', accessToken })
}

// Log-out, or the API refused to renew the session.
export function endSession() {
  useSessionStore.setState({ status: 'logged-out', accessToken: null })
}
