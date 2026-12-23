// The page the link in the invitation email opens (FR-COL-05). It works for everyone. To accept,
// the person must be logged in with a verified account that has the invited email, so the page
// leads them there step by step. The API checks all of it again.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router'

import { LoadingScreen } from '@/components/LoadingScreen'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { logOut } from '@/features/auth/auth-api'
import { authErrorMessage } from '@/features/auth/auth-errors'
import type { ReturnState } from '@/features/auth/return-to'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import { useSendVerificationEmail } from '@/features/auth/useSendVerificationEmail'
import { MY_BOARDS_KEY } from '@/features/boards/useMyBoards'
import { usePageTitle } from '@/hooks/usePageTitle'
import { ApiError } from '@/lib/api-client'
import { notifyError, notifySuccess } from '@/lib/notify'
import { ROLE_LABELS } from '@/lib/role-labels'
import { endSession, useSessionStore } from '@/lib/session-store'

import { acceptInvitation } from './members-api'

// The API's answers that need their own button (docs/api.md).
const BAD_LINK_CODE = 'invalid_token'
const WRONG_ACCOUNT_CODE = 'wrong_account'
const ALREADY_MEMBER_CODE = 'conflict'

export function AcceptInvitationPage() {
  usePageTitle('Invitation')
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token')
  const status = useSessionStore((state) => state.status)

  if (!token) return <BadLink />
  if (status === 'loading') return <LoadingScreen />
  if (status === 'logged-out') return <LogInFirst />
  return <LoggedIn token={token} />
}

function Step({
  title,
  description,
  children,
}: {
  title: string
  description: ReactNode
  children?: ReactNode
}) {
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-xl">{title}</CardTitle>
          <CardDescription className="wrap-anywhere">
            {description}
          </CardDescription>
        </CardHeader>
        {children && (
          <CardContent className="space-y-4">{children}</CardContent>
        )}
      </Card>
    </main>
  )
}

function BadLink() {
  return (
    <Step
      title="This invitation does not work"
      description="It is invalid, has expired or was already used. Please ask for a new one."
    >
      <Button asChild variant="outline">
        <Link to="/boards">Go to Boardly</Link>
      </Button>
    </Step>
  )
}

function LogInFirst() {
  const { pathname, search } = useLocation()
  const state: ReturnState = { returnTo: pathname + search }
  return (
    <Step
      title="You are invited to a board"
      description="To accept, use the email address that got the invitation. Afterwards you come back here."
    >
      <div className="flex flex-wrap gap-3">
        <Button asChild>
          <Link to="/login" state={state}>
            Log in
          </Link>
        </Button>
        <Button asChild variant="outline">
          <Link to="/sign-up" state={state}>
            Create an account
          </Link>
        </Button>
      </div>
    </Step>
  )
}

function LoggedIn({ token }: { token: string }) {
  const user = useCurrentUser()

  if (user.isPending) return <LoadingScreen />
  if (!user.data) {
    return (
      <Step
        title="We could not load your account"
        description={authErrorMessage(user.error)}
      >
        <Button onClick={() => void user.refetch()} disabled={user.isFetching}>
          {user.isFetching ? 'Trying...' : 'Try again'}
        </Button>
      </Step>
    )
  }
  if (!user.data.is_verified) return <VerifyFirst email={user.data.email} />
  return <Accept token={token} email={user.data.email} />
}

// When the user is loaded again and is verified, the next step replaces this one. That happens by
// itself when they come back from another tab (TanStack Query does it). The button is for someone
// who opened the link on another device, such as a phone.
function VerifyFirst({ email }: { email: string }) {
  const sendMutation = useSendVerificationEmail()
  const { refetch } = useCurrentUser()
  const checkMutation = useMutation({
    mutationFn: async () => {
      const { data } = await refetch({ throwOnError: true })
      return data?.is_verified ?? false
    },
  })

  return (
    <Step
      title="Verify your email first"
      description={
        <>
          You are logged in as {email}. We will email you a link that verifies
          your account. Open it, then come back to this page.
        </>
      }
    >
      {(checkMutation.isError || checkMutation.data === false) && (
        <Alert variant="destructive">
          <AlertDescription>
            {checkMutation.isError
              ? authErrorMessage(checkMutation.error)
              : 'Your email is not verified yet. Open the link in the email first.'}
          </AlertDescription>
        </Alert>
      )}
      <div className="flex flex-wrap gap-3">
        <Button
          onClick={() => sendMutation.mutate()}
          disabled={sendMutation.isPending}
        >
          {sendMutation.isPending
            ? 'Sending...'
            : sendMutation.isSuccess
              ? 'Send again'
              : 'Send verification email'}
        </Button>
        <Button
          variant="outline"
          onClick={() => checkMutation.mutate()}
          disabled={checkMutation.isPending}
        >
          {checkMutation.isPending ? 'Checking...' : 'I have verified it'}
        </Button>
        <OtherAccountButton />
      </div>
    </Step>
  )
}

function Accept({ token, email }: { token: string; email: string }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const acceptMutation = useMutation({
    mutationFn: () => acceptInvitation(token),
    onSuccess: async ({ board_id, role }) => {
      void queryClient.invalidateQueries({ queryKey: MY_BOARDS_KEY })
      // "replace": the link is used up, so the Back button must not lead to it.
      await navigate(`/boards/${board_id}`, { replace: true })
      notifySuccess(`You joined the board as ${ROLE_LABELS[role]}.`)
    },
  })

  const { error } = acceptMutation
  const code = error instanceof ApiError ? error.code : null
  if (code === BAD_LINK_CODE) return <BadLink />

  return (
    <Step
      title="You are invited to a board"
      description={<>You are logged in as {email}.</>}
    >
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{authErrorMessage(error)}</AlertDescription>
        </Alert>
      )}
      <div className="flex flex-wrap gap-3">
        {code === ALREADY_MEMBER_CODE ? (
          <Button asChild>
            <Link to="/boards">Go to my boards</Link>
          </Button>
        ) : (
          code !== WRONG_ACCOUNT_CODE && (
            <Button
              onClick={() => acceptMutation.mutate()}
              // Stays off after a success too, until the board opens.
              disabled={acceptMutation.isPending || acceptMutation.isSuccess}
            >
              {acceptMutation.isPending
                ? 'Joining...'
                : error
                  ? 'Try again'
                  : 'Accept invitation'}
            </Button>
          )
        )}
        <OtherAccountButton />
      </div>
    </Step>
  )
}

// After the log-out this page shows "Log in" and "Create an account" by itself.
function OtherAccountButton() {
  const logOutMutation = useMutation({
    mutationFn: logOut,
    onSuccess: () => endSession(),
    onError: (error) => notifyError(authErrorMessage(error)),
  })
  return (
    <Button
      variant="outline"
      onClick={() => logOutMutation.mutate()}
      disabled={logOutMutation.isPending}
    >
      {logOutMutation.isPending ? 'Logging out...' : 'Use another account'}
    </Button>
  )
}
