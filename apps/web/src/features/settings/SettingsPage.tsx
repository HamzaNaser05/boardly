// The Settings page. For now it has the Account section: who you are and whether your
// email is verified (FR-AUTH-07, FR-AUTH-08). The preferences come in a later PR.
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { sendVerificationEmail } from '@/features/auth/auth-api'
import { authErrorMessage } from '@/features/auth/auth-errors'
import {
  CURRENT_USER_KEY,
  useCurrentUser,
} from '@/features/auth/useCurrentUser'
import { ApiError } from '@/lib/api-client'

const ALREADY_VERIFIED_CODE = 'already_verified'

export function SettingsPage() {
  const queryClient = useQueryClient()
  const { data: user, error, isPending } = useCurrentUser()

  const sendMutation = useMutation({
    mutationFn: sendVerificationEmail,
    onError: (sendError) => {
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
    <main className="mx-auto max-w-2xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold tracking-tight">Settings</h1>

      <Card>
        <CardHeader>
          <CardTitle>Account</CardTitle>
          <CardDescription>Your details and email status.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {isPending && (
            <p className="text-sm text-muted-foreground">Loading...</p>
          )}
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{authErrorMessage(error)}</AlertDescription>
            </Alert>
          )}
          {user && (
            <>
              <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
                <dt className="text-muted-foreground">Name</dt>
                <dd>{user.display_name}</dd>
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
                  {sendMutation.isSuccess && (
                    <Alert>
                      <AlertDescription>
                        Email sent. Check your inbox.
                      </AlertDescription>
                    </Alert>
                  )}
                  {sendMutation.isError && (
                    <Alert variant="destructive">
                      <AlertDescription>
                        {authErrorMessage(sendMutation.error)}
                      </AlertDescription>
                    </Alert>
                  )}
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
    </main>
  )
}
