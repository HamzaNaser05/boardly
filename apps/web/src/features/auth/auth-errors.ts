import { ApiError } from '@/lib/api-client'

const GENERAL_ERROR_MESSAGE = 'Something went wrong. Please try again.'

// The text shown to the user for each error code of the auth calls (codes: docs/api.md).
const MESSAGES: Record<string, string> = {
  email_taken: 'This email already has an account. Try logging in instead.',
  invalid_credentials: 'Wrong email or password.',
  account_disabled: 'This account has been disabled.',
  validation_error: 'Please check the form and try again.',
}

export function authErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return GENERAL_ERROR_MESSAGE
  // Other codes (network_error, unknown_error, ...) already carry a clear message.
  return MESSAGES[error.code] ?? error.message
}
