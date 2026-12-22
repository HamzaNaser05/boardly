import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { startSession } from '@/lib/session-store'

import { logIn } from './auth-api'
import { authErrorMessage } from './auth-errors'
import { logInSchema, type LogInValues } from './auth-schemas'
import { AuthLayout } from './AuthLayout'
import { FormField } from './FormField'
import { useReturnTo, type ReturnState } from './return-to'
import { CURRENT_USER_KEY } from './useCurrentUser'

export function LoginPage() {
  const navigate = useNavigate()
  const returnTo = useReturnTo()
  const queryClient = useQueryClient()

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LogInValues>({ resolver: zodResolver(logInSchema) })

  const logInMutation = useMutation({
    mutationFn: logIn,
    onSuccess: async (token) => {
      // The token stays in memory only (NFR-SEC-02).
      startSession(token.access_token)
      // Forget any "not logged in" answer from before, so the next page asks again.
      await queryClient.invalidateQueries({ queryKey: CURRENT_USER_KEY })
      // "replace": PublicOnly goes there too, and the Back button should not show it twice.
      await navigate(returnTo, { replace: true })
    },
  })

  return (
    <AuthLayout
      active="/login"
      title="Welcome back"
      subtitle="Log in to see your boards."
    >
      <form
        noValidate
        onSubmit={(event) => {
          void handleSubmit((values) => logInMutation.mutate(values))(event)
        }}
        className="space-y-4"
      >
        {logInMutation.isError && (
          <Alert variant="destructive">
            <AlertDescription>
              {authErrorMessage(logInMutation.error)}
            </AlertDescription>
          </Alert>
        )}
        <FormField
          id="email"
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register('email')}
        />
        <FormField
          id="password"
          label="Password"
          type="password"
          autoComplete="current-password"
          error={errors.password?.message}
          {...register('password')}
        />
        <Button
          type="submit"
          className="w-full"
          disabled={logInMutation.isPending}
        >
          {logInMutation.isPending ? 'Logging in...' : 'Log in'}
        </Button>
      </form>
      <p className="mt-5 text-sm text-muted-foreground">
        New to Boardly?{' '}
        <Link
          to="/sign-up"
          state={{ returnTo } satisfies ReturnState}
          className="font-semibold underline"
        >
          Create an account
        </Link>
      </p>
    </AuthLayout>
  )
}
