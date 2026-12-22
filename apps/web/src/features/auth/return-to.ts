// Where to go after logging in or signing up. Normally the dashboard. The invitation page sends
// people to log in with a `returnTo` state, so they come back to their invitation (FR-COL-05).
//
// It travels in the browser's navigation state and not in the address (like /login?next=...):
// then nobody can make a log-in link that leads to another site, and the invitation's secret
// token is not copied into one more address.
import { useLocation } from 'react-router'

const DEFAULT_PAGE = '/boards'

export type ReturnState = { returnTo: string }

export function useReturnTo(): string {
  const state = useLocation().state as Partial<ReturnState> | null
  return state?.returnTo ?? DEFAULT_PAGE
}
