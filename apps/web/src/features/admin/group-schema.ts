// The rules of the group form, the same as in the API (docs/api.md).
import { z } from 'zod'

import type { PermissionKey } from '@/features/board-view/board-view-api'

const NAME_MAX_LENGTH = 100

export const groupSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, 'Enter a name.')
    .max(NAME_MAX_LENGTH, `Use at most ${NAME_MAX_LENGTH} characters.`),
  permissions: z
    .array(z.custom<PermissionKey>())
    .min(1, 'Choose at least one permission.'),
})

export type GroupValues = z.infer<typeof groupSchema>
