// The rules the list forms check before sending anything. They copy the API's rules so the
// user gets a message at once. The API checks again.
import { z } from 'zod'

// Same limit as the API (apps/api: app/models/list.py).
export const LIST_TITLE_MAX_LENGTH = 200

// Spaces at the start and end are removed first.
export const listSchema = z.object({
  title: z
    .string()
    .trim()
    .min(1, 'Enter a title.')
    .max(
      LIST_TITLE_MAX_LENGTH,
      `Use at most ${LIST_TITLE_MAX_LENGTH} characters.`,
    ),
})

export type ListValues = z.infer<typeof listSchema>
