import { describe, expect, it } from 'vitest'

import { ApiError } from '@/lib/api-client'

import { authErrorMessage } from './auth-errors'

function apiError(code: string, message = 'From the server.') {
  return new ApiError({ status: 400, code, message })
}

describe('authErrorMessage', () => {
  it('has its own text for the codes of the auth calls', () => {
    expect(authErrorMessage(apiError('invalid_credentials'))).toBe(
      'Wrong email or password.',
    )
    expect(authErrorMessage(apiError('email_taken'))).toContain(
      'already has an account',
    )
    expect(authErrorMessage(apiError('account_disabled'))).toContain('disabled')
  })

  it("uses the error's own message for other codes", () => {
    expect(authErrorMessage(apiError('network_error', 'No connection.'))).toBe(
      'No connection.',
    )
  })

  it('gives a general message for an error that is not an ApiError', () => {
    expect(authErrorMessage(new Error('boom'))).toBe(
      'Something went wrong. Please try again.',
    )
  })
})
