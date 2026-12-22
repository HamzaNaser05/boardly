// The Settings page: the Account card (email and verification, FR-AUTH-07, FR-AUTH-08), the
// Profile card (display name) and the Preferences card (theme, time zone, ...).
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { sendVerificationEmail } from '@/features/auth/auth-api'
import { authErrorMessage } from '@/features/auth/auth-errors'
import {
  CURRENT_USER_KEY,
  useCurrentUser,
} from '@/features/auth/useCurrentUser'
import { ApiError } from '@/lib/api-client'
import { notifyError, notifySuccess } from '@/lib/notify'

import { PreferencesCard } from './PreferencesCard'
import { ProfileCard } from './ProfileCard'

const ALREADY_VERIFIED_CODE = 'already_verified'

// The two lines (email and status) that the card shows once the user has loaded.
function AccountSkeleton() {
  return (
    <LoadingPlaceholder className="space-y-2">
      <Skeleton className="h-5 w-64" />
      <Skeleton className="h-5 w-32" />
    </LoadingPlaceholder>
  )
}

export function SettingsPage() {
  const queryClient = useQueryClient()
  const { data: user, error, isPending } = useCurrentUser()

  const sendMutation = useMutation({
    mutationFn: sendVerificationEmail,
    onSuccess: () => notifySuccess('Email sent. Check your inbox.'),
    onError: (sendError) => {
      notifyError(authErrorMessage(sendError))
      // Verified in another tab or browser: our copy of the user is out of date.
      if (
        sendError instanceof ApiError &&
        sendError.code === ALREADY_VERIFIED_CODE
      ) {
        void queryClient.invalidateQueries({ queryKey: CURRENT_USER_KEY })
      }
    },
  })

  return (
    <main className="mx-auto w-full max-w-2xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold tracking-tight">Settings</h1>

      <Card>
        <CardHeader>
          <CardTitle>Account</CardTitle>
          <CardDescription>
            Your email and whether it is verified.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {isPending && <AccountSkeleton />}
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{authErrorMessage(error)}</AlertDescription>
            </Alert>
          )}
          {user && (
            <>
              <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
                <dt className="text-muted-foreground">Email</dt>
                <dd>{user.email}</dd>
                <dt className="text-muted-foreground">Status</dt>
                <dd>
                  {user.is_verified ? (
                    <Badge>Verified</Badge>
                  ) : (
                    <Badge variant="warning">Not verified</Badge>
                  )}
                </dd>
              </dl>

              {!user.is_verified && (
                <div className="space-y-3 border-t pt-4">
                  <p className="text-sm text-muted-foreground">
                    We will email you a link that verifies your account. The
                    link works once and expires after 24 hours.
                  </p>
                  <Button
                    onClick={() => sendMutation.mutate()}
                    disabled={sendMutation.isPending}
                  >
                    {sendMutation.isPending
                      ? 'Sending...'
                      : sendMutation.isSuccess
                        ? 'Send again'
                        : 'Verify account'}
                  </Button>
                </div>
              )}
            </>
          )}
        </CardContent>
      </Card>

      <ProfileCard />
      <PreferencesCard />
    </main>
  )
}
