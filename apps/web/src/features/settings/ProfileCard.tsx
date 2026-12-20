// The Profile card: change the display name (FR-AUTH-12). The initials circle in the
// header is built from the name, so it changes with it.
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { displayName } from '@/features/auth/auth-schemas'
import { FormField } from '@/features/auth/FormField'
import {
  CURRENT_USER_KEY,
  useCurrentUser,
  type User,
} from '@/features/auth/useCurrentUser'
import { notifyError, notifySuccess } from '@/lib/notify'

import { updateDisplayName } from './settings-api'

const profileSchema = z.object({ displayName })
type ProfileValues = z.infer<typeof profileSchema>

export function ProfileCard() {
  const { data: user, error, isPending } = useCurrentUser()

  return (
    <Card>
      <CardHeader>
        <CardTitle>Profile</CardTitle>
        <CardDescription>
          The name other people see. Your initials come from it.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {isPending && <ProfileSkeleton />}
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{authErrorMessage(error)}</AlertDescription>
          </Alert>
        )}
        {user && <ProfileForm user={user} />}
      </CardContent>
    </Card>
  )
}

// The same shape as the form below (a label, a field and the Save button), so the card
// does not change size when the name arrives.
function ProfileSkeleton() {
  return (
    <LoadingPlaceholder>
      <div className="space-y-2">
        <Skeleton className="h-3.5 w-24" />
        <Skeleton className="h-10 w-full" />
      </div>
      <Skeleton className="h-10 w-16" />
    </LoadingPlaceholder>
  )
}

function ProfileForm({ user }: { user: User }) {
  const queryClient = useQueryClient()

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isDirty },
  } = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: { displayName: user.display_name },
  })

  const saveMutation = useMutation({
    mutationFn: updateDisplayName,
    onSuccess: (updatedUser) => {
      // The header reads the same cached user, so the new name shows there at once.
      queryClient.setQueryData(CURRENT_USER_KEY, updatedUser)
      // The form now starts from the saved name (without the spaces that were removed).
      reset({ displayName: updatedUser.display_name })
      notifySuccess('Name saved.')
    },
    onError: (saveError) => notifyError(authErrorMessage(saveError)),
  })

  return (
    <form
      noValidate
      onSubmit={(event) => {
        void handleSubmit((values) => saveMutation.mutate(values.displayName))(
          event,
        )
      }}
      className="space-y-4"
    >
      <FormField
        id="display-name"
        label="Display name"
        autoComplete="name"
        error={errors.displayName?.message}
        {...register('displayName')}
      />
      <Button type="submit" disabled={!isDirty || saveMutation.isPending}>
        {saveMutation.isPending ? 'Saving...' : 'Save'}
      </Button>
    </form>
  )
}
