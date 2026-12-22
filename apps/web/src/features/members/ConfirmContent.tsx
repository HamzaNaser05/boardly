// What is inside the "are you sure?" dialogs of the members window. The API acts at once.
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
  action,
  onConfirm,
  isPending,
  error,
}: {
  title: string
  // What will happen.
  children: ReactNode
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
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancel</Button>
        </DialogClose>
        <Button variant="destructive" onClick={onConfirm} disabled={isPending}>
          {isPending ? 'One moment...' : action}
        </Button>
      </DialogFooter>
    </>
  )
}
