// The rules of the "Invite someone" form. The API checks again.
import { z } from 'zod'

import { email } from '@/features/auth/auth-schemas'

export const inviteSchema = z.object({
  email,
  role: z.enum(['admin', 'editor', 'viewer']),
})

export type InviteValues = z.infer<typeof inviteSchema>
