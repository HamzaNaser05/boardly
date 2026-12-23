// What is inside the "Edit name" window of a user (FR-ADM-02). Only the name: with an email or a
// password, an admin could take over the account.
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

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
import { displayName } from '@/features/auth/auth-schemas'
import { FormField } from '@/features/auth/FormField'

import { renameUser, type AdminUser } from './admin-api'
import { useUserChange } from './useUserChange'

const nameSchema = z.object({ displayName })
type NameValues = z.infer<typeof nameSchema>

export function EditUserContent({
  user,
  onSaved,
}: {
  user: AdminUser
  onSaved: () => void
}) {
  const {
    register,
    handleSubmit,
    formState: { errors, isDirty },
  } = useForm<NameValues>({
    resolver: zodResolver(nameSchema),
    defaultValues: { displayName: user.display_name },
  })

  const saveMutation = useUserChange({
    user,
    save: (values: NameValues) => renameUser(user.id, values.displayName),
    message: () => 'Name saved.',
    onSaved,
  })

  return (
    <>
      <DialogHeader>
        <DialogTitle>Edit name</DialogTitle>
        <DialogDescription className="wrap-anywhere">
          The account of {user.email}. Everyone who shares a board with them
          sees the new name.
        </DialogDescription>
      </DialogHeader>
      <form
        noValidate
        onSubmit={(event) => {
          void handleSubmit((values) => saveMutation.mutate(values))(event)
        }}
        // Fills the window, so the buttons are at the bottom.
        className="flex grow flex-col gap-5"
      >
        {saveMutation.isError && (
          <Alert variant="destructive">
            <AlertDescription>
              {authErrorMessage(saveMutation.error)}
            </AlertDescription>
          </Alert>
        )}
        <FormField
          id="user-name"
          label="Display name"
          autoComplete="off"
          error={errors.displayName?.message}
          {...register('displayName')}
        />
        <DialogFooter>
          <DialogClose asChild>
            <Button type="button" variant="outline">
              Cancel
            </Button>
          </DialogClose>
          <Button type="submit" disabled={!isDirty || saveMutation.isPending}>
            {saveMutation.isPending ? 'Saving...' : 'Save'}
          </Button>
        </DialogFooter>
      </form>
    </>
  )
}
