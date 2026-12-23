// The "Log out" button. It first asks "Are you sure?", so a mistaken click does nothing.
import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { endSession } from '@/lib/session-store'

import { logOut } from './auth-api'
import { authErrorMessage } from './auth-errors'

export function LogOutDialog() {
  const [open, setOpen] = useState(false)

  const logOutMutation = useMutation({
    mutationFn: logOut,
    // The token is dropped only after the API confirmed. If it failed, the cookie is still
    // valid, so pretending the user is logged out would be wrong: a reload would log them in.
    // Ending the session sends the user to the log-in page (RequireAuth) and clears the cache.
    onSuccess: () => endSession(),
  })

  return (
    <Dialog
      open={open}
      onOpenChange={(isOpen) => {
        setOpen(isOpen)
        // Start clean the next time the dialog opens.
        if (!isOpen) logOutMutation.reset()
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline">Log out</Button>
      </DialogTrigger>
      <DialogContent size="small">
        <DialogHeader>
          <DialogTitle>Log out?</DialogTitle>
          <DialogDescription>
            Are you sure you want to log out?
          </DialogDescription>
        </DialogHeader>
        {logOutMutation.isError && (
          <Alert variant="destructive">
            <AlertDescription>
              {authErrorMessage(logOutMutation.error)}
            </AlertDescription>
          </Alert>
        )}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button
            onClick={() => logOutMutation.mutate()}
            disabled={logOutMutation.isPending}
          >
            {logOutMutation.isPending ? 'Logging out...' : 'Log out'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
