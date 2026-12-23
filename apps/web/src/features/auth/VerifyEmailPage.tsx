// The page the link in the verification email opens (FR-AUTH-09). It works for everyone,
// logged in or not, because the link may be opened in another browser.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { Link, useSearchParams } from 'react-router'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { usePageTitle } from '@/hooks/usePageTitle'
import { ApiError } from '@/lib/api-client'
import { useSessionStore } from '@/lib/session-store'

import { verifyEmail } from './auth-api'
import { authErrorMessage } from './auth-errors'
import { CURRENT_USER_KEY } from './useCurrentUser'

const INVALID_TOKEN_CODE = 'invalid_token'
const BAD_LINK_MESSAGE =
  'This link is invalid or has expired. Please ask for a new one.'

// What the page is showing.
type Step = 'checking' | 'verified' | 'bad-link' | 'failed'

export function VerifyEmailPage() {
  usePageTitle('Verify your email')
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token')
  const loggedIn = useSessionStore((state) => state.status === 'logged-in')
  const queryClient = useQueryClient()

  const verifyMutation = useMutation({
    mutationFn: verifyEmail,
    // The header banner and the Settings page read the user: make them ask again.
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: CURRENT_USER_KEY }),
  })

  // The link works only once. In development React runs effects twice (StrictMode), which
  // would use the link up on the first call and show an error on the second. This flag
  // makes sure the call is sent once per page. (Checked in the browser: without it the page
  // sent two calls, 204 then 400, and showed "This link does not work" for a verified account.)
  const requestSent = useRef(false)
  useEffect(() => {
    if (token === null || requestSent.current) return
    requestSent.current = true
    verifyMutation.mutate(token)
    // The call must happen once only, so the effect depends on the token alone.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  let step: Step = 'checking'
  if (token === null) {
    step = 'bad-link'
  } else if (verifyMutation.isSuccess) {
    step = 'verified'
  } else if (verifyMutation.isError) {
    const error = verifyMutation.error
    const refused =
      error instanceof ApiError && error.code === INVALID_TOKEN_CODE
    step = refused ? 'bad-link' : 'failed'
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <Card className="w-full max-w-md">
        {step === 'checking' && (
          <>
            <CardHeader>
              <CardTitle className="text-xl">Verifying your email...</CardTitle>
              <CardDescription>This takes a moment.</CardDescription>
            </CardHeader>
          </>
        )}
        {step === 'verified' && (
          <>
            <CardHeader>
              <CardTitle className="text-xl">
                Your account is verified
              </CardTitle>
              <CardDescription>
                Thank you. You can now invite people to your boards and accept
                invitations.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild>
                <Link to={loggedIn ? '/boards' : '/login'}>
                  {loggedIn ? 'Go to my boards' : 'Log in'}
                </Link>
              </Button>
            </CardContent>
          </>
        )}
        {step === 'bad-link' && (
          <>
            <CardHeader>
              <CardTitle className="text-xl">This link does not work</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <Alert variant="destructive">
                <AlertDescription>{BAD_LINK_MESSAGE}</AlertDescription>
              </Alert>
              {/* A new link is asked for on the Settings page, which needs a log-in. */}
              <Button asChild>
                <Link to={loggedIn ? '/settings' : '/login'}>
                  {loggedIn ? 'Go to Settings' : 'Log in'}
                </Link>
              </Button>
            </CardContent>
          </>
        )}
        {step === 'failed' && (
          <>
            <CardHeader>
              <CardTitle className="text-xl">
                We could not check the link
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <Alert variant="destructive">
                <AlertDescription>
                  {authErrorMessage(verifyMutation.error)}
                </AlertDescription>
              </Alert>
              <Button
                onClick={() => {
                  if (token !== null) verifyMutation.mutate(token)
                }}
              >
                Try again
              </Button>
            </CardContent>
          </>
        )}
      </Card>
    </main>
  )
}
