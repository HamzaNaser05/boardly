// What is inside an "are you sure?" dialog, for the members window and the admin pages. The API
// acts at once, so this is the only question.
import type { ReactNode } from 'react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  DialogClose,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { authErrorMessage } from '@/features/auth/auth-errors'

export function ConfirmContent({
  title,
  children,
  field,
  canConfirm = true,
  action,
  onConfirm,
  isPending,
  error,
}: {
  title: string
  // What will happen.
  children: ReactNode
  // Something to fill in first. The red button waits for `canConfirm`.
  field?: ReactNode
  canConfirm?: boolean
  // The words on the red button.
  action: string
  onConfirm: () => void
  isPending: boolean
  error: Error | null
}) {
  return (
    <>
      <DialogHeader>
        <DialogTitle className="pr-8 leading-snug wrap-anywhere">
          {title}
        </DialogTitle>
        <DialogDescription className="wrap-anywhere">
          {children}
        </DialogDescription>
      </DialogHeader>
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{authErrorMessage(error)}</AlertDescription>
        </Alert>
      )}
      {field}
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancel</Button>
        </DialogClose>
        <Button
          variant="destructive"
          onClick={onConfirm}
          disabled={isPending || !canConfirm}
        >
          {isPending ? 'One moment...' : action}
        </Button>
      </DialogFooter>
    </>
  )
}
