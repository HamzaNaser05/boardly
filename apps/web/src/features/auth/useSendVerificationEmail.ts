// Emails the logged-in user a link that verifies their account (FR-AUTH-08). The Settings page
// and the invitation page both use it.
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { ApiError } from '@/lib/api-client'
import { notifyError, notifySuccess } from '@/lib/notify'

import { sendVerificationEmail } from './auth-api'
import { authErrorMessage } from './auth-errors'
import { CURRENT_USER_KEY } from './useCurrentUser'

const ALREADY_VERIFIED_CODE = 'already_verified'

export function useSendVerificationEmail() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: sendVerificationEmail,
    onSuccess: () => notifySuccess('Email sent. Check your inbox.'),
    onError: (error) => {
      notifyError(authErrorMessage(error))
      // Verified in another tab or browser: our copy of the user is out of date.
      if (error instanceof ApiError && error.code === ALREADY_VERIFIED_CODE) {
        void queryClient.invalidateQueries({ queryKey: CURRENT_USER_KEY })
      }
    },
  })
}
