import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { setAccessToken } from '@/lib/access-token'

import { logIn, signUp } from './auth-api'
import { authErrorMessage } from './auth-errors'
import {
  PASSWORD_MIN_LENGTH,
  signUpSchema,
  type SignUpValues,
} from './auth-schemas'
import { AuthLayout } from './AuthLayout'
import { FormField } from './FormField'
import { CURRENT_USER_KEY } from './useCurrentUser'

export function SignUpPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<SignUpValues>({ resolver: zodResolver(signUpSchema) })

  const signUpMutation = useMutation({
    // Sign-up does not log the user in, so we log in right after with the same details.
    mutationFn: async (values: SignUpValues) => {
      await signUp({
        email: values.email,
        display_name: values.displayName,
        password: values.password,
      })
      return logIn({ email: values.email, password: values.password })
    },
    onSuccess: async (token) => {
      setAccessToken(token.access_token)
      await queryClient.invalidateQueries({ queryKey: CURRENT_USER_KEY })
      await navigate('/boards')
    },
  })

  return (
    <AuthLayout
      active="/sign-up"
      title="Create your account"
      subtitle="It takes less than a minute."
    >
      <form
        noValidate
        onSubmit={(event) => {
          void handleSubmit((values) => signUpMutation.mutate(values))(event)
        }}
        className="space-y-4"
      >
        {signUpMutation.isError && (
          <Alert variant="destructive">
            <AlertDescription>
              {authErrorMessage(signUpMutation.error)}
            </AlertDescription>
          </Alert>
        )}
        <FormField
          id="display-name"
          label="Display name"
          autoComplete="name"
          error={errors.displayName?.message}
          {...register('displayName')}
        />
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
          autoComplete="new-password"
          hint={`At least ${PASSWORD_MIN_LENGTH} characters.`}
          error={errors.password?.message}
          {...register('password')}
        />
        <Button
          type="submit"
          className="w-full"
          disabled={signUpMutation.isPending}
        >
          {signUpMutation.isPending ? 'Creating account...' : 'Create account'}
        </Button>
      </form>
      <p className="mt-5 text-sm text-muted-foreground">
        Already have an account?{' '}
        <Link to="/login" className="font-semibold underline">
          Log in
        </Link>
      </p>
    </AuthLayout>
  )
}
