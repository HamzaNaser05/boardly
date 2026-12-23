// The rules for the text of a comment, checked before sending anything. They copy the API's
// rules so the user gets a message at once. The API checks again.
import { z } from 'zod'

// Same limit as the API (apps/api: app/schemas/comment.py).
export const COMMENT_BODY_MAX_LENGTH = 5_000

export const commentSchema = z.object({
  body: z
    .string()
    .trim()
    .min(1, 'Write something first.')
    .max(
      COMMENT_BODY_MAX_LENGTH,
      `Use at most ${COMMENT_BODY_MAX_LENGTH} characters.`,
    ),
})

export type CommentValues = z.infer<typeof commentSchema>
