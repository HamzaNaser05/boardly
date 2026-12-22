// The rules the board form checks before sending anything. They copy the API's rules so the
// user gets a message at once. The API checks again.
import { z } from 'zod'

// Same limits as the API (apps/api: app/models/board.py and app/schemas/board.py).
export const BOARD_TITLE_MAX_LENGTH = 200
export const BOARD_DESCRIPTION_MAX_LENGTH = 2000

// Spaces at the start and end are removed first.
export const boardSchema = z.object({
  title: z
    .string()
    .trim()
    .min(1, 'Enter a title.')
    .max(
      BOARD_TITLE_MAX_LENGTH,
      `Use at most ${BOARD_TITLE_MAX_LENGTH} characters.`,
    ),
  // May be empty: the API then stores "no description".
  description: z
    .string()
    .trim()
    .max(
      BOARD_DESCRIPTION_MAX_LENGTH,
      `Use at most ${BOARD_DESCRIPTION_MAX_LENGTH} characters.`,
    ),
})

export type BoardValues = z.infer<typeof boardSchema>
