// The "Delete" button of a comment, and its "are you sure?" dialog (FR-CMT-03).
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
import { authErrorMessage } from '@/features/auth/auth-errors'

export function DeleteComment({ onDelete }: { onDelete: () => Promise<void> }) {
  const [isOpen, setIsOpen] = useState(false)
  const deleteMutation = useMutation({
    mutationFn: onDelete,
    onSuccess: () => setIsOpen(false),
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        <Button variant="ghost" size="xs">
          Delete
        </Button>
      </DialogTrigger>
      <DialogContent size="small">
        <DialogHeader>
          <DialogTitle>Delete comment?</DialogTitle>
          <DialogDescription>
            It will be deleted for everyone. This cannot be undone.
          </DialogDescription>
        </DialogHeader>
        {deleteMutation.isError && (
          <Alert variant="destructive">
            <AlertDescription>
              {authErrorMessage(deleteMutation.error)}
            </AlertDescription>
          </Alert>
        )}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button
            variant="destructive"
            onClick={() => deleteMutation.mutate()}
            disabled={deleteMutation.isPending}
          >
            {deleteMutation.isPending ? 'Deleting...' : 'Delete comment'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
