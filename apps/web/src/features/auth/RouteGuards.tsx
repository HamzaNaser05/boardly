// Decide who may see a page (FR-AUTH-06). They wrap pages as "layout routes" in router.tsx:
// every page inside is checked, so a new page cannot forget the check.
import { Navigate, Outlet } from 'react-router'

import { LoadingScreen } from '@/components/LoadingScreen'
import { useSessionStore } from '@/lib/session-store'

import { useReturnTo } from './return-to'

// For pages that need a logged-in user. Everyone else is sent to the log-in page.
export function RequireAuth() {
  const status = useSessionStore((state) => state.status)

  if (status === 'loading') return <LoadingScreen />
  if (status === 'logged-out') return <Navigate to="/login" replace />
  return <Outlet />
}

// For log-in and sign-up. Someone who is already logged in has no use for them.
export function PublicOnly() {
  const returnTo = useReturnTo()
  const status = useSessionStore((state) => state.status)

  if (status === 'loading') return <LoadingScreen />
  if (status === 'logged-in') return <Navigate to={returnTo} replace />
  return <Outlet />
}
