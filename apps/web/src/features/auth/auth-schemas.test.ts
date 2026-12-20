import { describe, expect, it } from 'vitest'

import {
  DISPLAY_NAME_MAX_LENGTH,
  logInSchema,
  PASSWORD_MAX_LENGTH,
  PASSWORD_MIN_LENGTH,
  signUpSchema,
} from './auth-schemas'

const GOOD = {
  email: 'hamza@example.com',
  displayName: 'Hamza Naser',
  password: 'correct horse',
}

describe('signUpSchema', () => {
  it('accepts a good form and removes spaces around the email and name', () => {
    const result = signUpSchema.parse({
      ...GOOD,
      email: ' hamza@example.com ',
      displayName: ' Hamza Naser ',
    })
    expect(result).toEqual(GOOD)
  })

  it('checks the password length limits', () => {
    const short = 'a'.repeat(PASSWORD_MIN_LENGTH - 1)
    const long = 'a'.repeat(PASSWORD_MAX_LENGTH + 1)
    expect(signUpSchema.safeParse({ ...GOOD, password: short }).success).toBe(
      false,
    )
    expect(signUpSchema.safeParse({ ...GOOD, password: long }).success).toBe(
      false,
    )
    expect(
      signUpSchema.safeParse({ ...GOOD, password: short + 'a' }).success,
    ).toBe(true)
  })

  it('rejects an empty or too long display name', () => {
    expect(signUpSchema.safeParse({ ...GOOD, displayName: '  ' }).success).toBe(
      false,
    )
    expect(
      signUpSchema.safeParse({
        ...GOOD,
        displayName: 'a'.repeat(DISPLAY_NAME_MAX_LENGTH + 1),
      }).success,
    ).toBe(false)
  })

  it('rejects a wrong email', () => {
    expect(signUpSchema.safeParse({ ...GOOD, email: 'nope' }).success).toBe(
      false,
    )
  })
})

describe('logInSchema', () => {
  it('has no minimum password length (old passwords must still work)', () => {
    expect(
      logInSchema.safeParse({ email: GOOD.email, password: 'a' }).success,
    ).toBe(true)
  })

  it('needs a password', () => {
    expect(
      logInSchema.safeParse({ email: GOOD.email, password: '' }).success,
    ).toBe(false)
  })
})
