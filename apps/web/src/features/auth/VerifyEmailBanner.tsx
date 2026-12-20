// The yellow bar under the header for users who have not verified their email (FR-AUTH-07).
// It disappears by itself once the user is verified.
import { Link } from 'react-router'

import { useCurrentUser } from './useCurrentUser'

export function VerifyEmailBanner() {
  const { data: user } = useCurrentUser()

  // While the user is loading, or when already verified, show nothing.
  if (!user || user.is_verified) return null

  return (
    <div
      role="status"
      className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-warning px-6 py-2 text-sm text-warning-foreground"
    >
      <span>
        Your email is not verified. Verify it to invite people to boards.
      </span>
      <Link to="/settings" className="font-semibold underline">
        Verify account
      </Link>
    </div>
  )
}
