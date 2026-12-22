// The rule for the title of a list or a card, checked before sending anything. It copies the
// API's rule so the user gets a message at once. The API checks again.
import { z } from 'zod'

// Same limit as the API, for both (apps/api: app/models/list.py and app/models/card.py).
export const TITLE_MAX_LENGTH = 200

// Spaces at the start and end are removed first.
export const titleSchema = z.object({
  title: z
    .string()
    .trim()
    .min(1, 'Enter a title.')
    .max(TITLE_MAX_LENGTH, `Use at most ${TITLE_MAX_LENGTH} characters.`),
})

export type TitleValues = z.infer<typeof titleSchema>
