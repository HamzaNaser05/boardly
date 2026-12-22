// The rules for the title and description of a card, checked before sending anything. They
// copy the API's rules so the user gets a message at once. The API checks again.
import { z } from 'zod'

import { titleSchema } from './title-schema'

// Same limit as the API (apps/api: app/schemas/card.py).
export const CARD_DESCRIPTION_MAX_LENGTH = 10_000

export const cardSchema = titleSchema.extend({
  // May be empty: the API then stores "no description".
  description: z
    .string()
    .trim()
    .max(
      CARD_DESCRIPTION_MAX_LENGTH,
      `Use at most ${CARD_DESCRIPTION_MAX_LENGTH} characters.`,
    ),
})

export type CardValues = z.infer<typeof cardSchema>
