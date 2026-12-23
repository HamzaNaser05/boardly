// The auth calls to the API. Each page uses these, never fetch directly.
import { apiFetch } from '@/lib/api-client'
import type { components } from '@/lib/api-types'

type SignUpBody = components['schemas']['UserCreate']
type NewUser = components['schemas']['UserRead']
type LogInBody = components['schemas']['LoginRequest']
type Token = components['schemas']['TokenRead']
type VerifyEmailBody = components['schemas']['VerifyEmailRequest']

// POST /auth/sign-up: creates an unverified account. It does not log the user in.
export function signUp(body: SignUpBody): Promise<NewUser> {
  return apiFetch<NewUser>('/auth/sign-up', { method: 'POST', body })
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

// POST /auth/send-verification-email: the API emails the logged-in user a link. Answers 204.
export function sendVerificationEmail(): Promise<void> {
  return apiFetch<void>('/auth/send-verification-email', { method: 'POST' })
}

// POST /auth/verify-email: the token comes from the link in the email. Answers 204, or
// 400 `invalid_token` if the link is wrong, expired or already used.
export function verifyEmail(token: string): Promise<void> {
  const body: VerifyEmailBody = { token }
  return apiFetch<void>('/auth/verify-email', { method: 'POST', body })
}
