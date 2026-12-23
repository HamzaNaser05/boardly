// Shows a page only to a user with this system-wide permission. Wraps pages in router.tsx, like
// RequireAuth. It is only for a clear message: the API checks every request again (NFR-SEC-05).
import { Link, Outlet } from 'react-router'

import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { PlaceholderPage } from '@/components/PlaceholderPage'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import type { PermissionKey } from '@/features/board-view/board-view-api'

export function RequirePermission({
  permission,
}: {
  permission: PermissionKey
}) {
  const { data: user, error, isPending, isFetching, refetch } = useCurrentUser()

  if (isPending) return <LoadingPlaceholder>{null}</LoadingPlaceholder>
  // We do not know what the user may do, so saying "no access" could be wrong.
  if (!user) {
    return (
      <main className="mx-auto w-full max-w-4xl space-y-4 px-6 py-10">
        <Alert variant="destructive">
          <AlertDescription>{authErrorMessage(error)}</AlertDescription>
        </Alert>
        <Button
          variant="outline"
          onClick={() => void refetch()}
          disabled={isFetching}
        >
          {isFetching ? 'Trying...' : 'Try again'}
        </Button>
      </main>
    )
  }
  if (!user.permissions.includes(permission)) {
    return (
      <>
        <PlaceholderPage
          title="No access"
          note="You don't have access to this page."
        />
        <p className="mx-auto w-full max-w-xl px-6">
          <Link className="font-semibold underline" to="/boards">
            Go to your boards
          </Link>
        </p>
      </>
    )
  }
  return <Outlet />
}
