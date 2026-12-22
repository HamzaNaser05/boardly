// The rules the sign-up and log-in forms check before sending anything.
// They copy the API's rules so the user gets a message at once. The API checks again:
// this is a convenience, not security.
import { z } from 'zod'

// Same limits as the API (apps/api: app/core/security.py and app/models/user.py).
export const PASSWORD_MIN_LENGTH = 8
export const PASSWORD_MAX_LENGTH = 128
export const DISPLAY_NAME_MAX_LENGTH = 100

// Spaces at the start and end are removed first. Also used to invite someone to a board.
export const email = z
  .string()
  .trim()
  .pipe(z.email('Enter a valid email address.'))

// Spaces at the start and end are removed first. Also used by the profile form.
export const displayName = z
  .string()
  .trim()
  .min(1, 'Enter your name.')
  .max(
    DISPLAY_NAME_MAX_LENGTH,
    `Use at most ${DISPLAY_NAME_MAX_LENGTH} characters.`,
  )

export const signUpSchema = z.object({
  email,
  displayName,
  password: z
    .string()
    .min(PASSWORD_MIN_LENGTH, `Use at least ${PASSWORD_MIN_LENGTH} characters.`)
    .max(PASSWORD_MAX_LENGTH, `Use at most ${PASSWORD_MAX_LENGTH} characters.`),
})

// No minimum length here: an old password must still be able to log in.
export const logInSchema = z.object({
  email,
  password: z.string().min(1, 'Enter your password.'),
})

export type SignUpValues = z.infer<typeof signUpSchema>
export type LogInValues = z.infer<typeof logInSchema>
