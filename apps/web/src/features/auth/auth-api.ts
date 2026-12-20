// The auth calls to the API. Each page uses these, never fetch directly.
import { apiFetch } from '@/lib/api-client'
import type { components } from '@/lib/api-types'

import type { User } from './useCurrentUser'

type SignUpBody = components['schemas']['UserCreate']
type LogInBody = components['schemas']['LoginRequest']
type Token = components['schemas']['TokenRead']

// POST /auth/sign-up: creates an unverified account. It does not log the user in.
export function signUp(body: SignUpBody): Promise<User> {
  return apiFetch<User>('/auth/sign-up', { method: 'POST', body })
}

// POST /auth/login: the answer holds the access token. The API also sets the
// refresh token cookie, which the page cannot read (NFR-SEC-02).
export function logIn(body: LogInBody): Promise<Token> {
  return apiFetch<Token>('/auth/login', { method: 'POST', body })
}

// POST /auth/logout: the API revokes the refresh token and deletes the cookie. Answers 204.
export function logOut(): Promise<void> {
  return apiFetch<void>('/auth/logout', { method: 'POST' })
}
