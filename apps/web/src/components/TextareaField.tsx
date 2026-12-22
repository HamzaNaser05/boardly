// A label, a big text field and its error message: like FormField, for longer texts.
import type { ComponentProps } from 'react'

import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'

export function TextareaField({
  id,
  label,
  error,
  ...textareaProps
}: {
  id: string
  label: string
  // The message of the rule the user broke, if any.
  error?: string
} & Omit<ComponentProps<typeof Textarea>, 'id'>) {
  const errorId = `${id}-error`

  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <Textarea
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        {...textareaProps}
      />
      {error && (
        <p id={errorId} className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  )
}
