// The frame around every page for a logged-in user: a header with the logo (a link to the
// boards), who is logged in, a link to Settings and the "Log out" button, and the banner
// for unverified users.
// A temporary version: the real navigation comes with the dashboard (M3).
import { Link, Outlet } from 'react-router'

import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { BrandMark } from '@/components/BrandMark'
import { Button } from '@/components/ui/button'
import { LogOutDialog } from '@/features/auth/LogOutDialog'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import { VerifyEmailBanner } from '@/features/auth/VerifyEmailBanner'
import { getInitials } from '@/lib/initials'

export function AppLayout() {
  const { data: user } = useCurrentUser()

  return (
    <div className="min-h-screen">
      <header className="flex items-center justify-between border-b bg-card px-6 py-3">
        <Link
          to="/boards"
          className="flex items-center gap-2 rounded-md text-lg font-bold outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <BrandMark className="size-8 text-lg" />
          Boardly
        </Link>
        <div className="flex items-center gap-3">
          {user && (
            <>
              <span className="hidden text-sm md:inline">
                {user.display_name}
              </span>
              <Avatar role="img" aria-label={user.display_name}>
                <AvatarFallback>
                  {getInitials(user.display_name)}
                </AvatarFallback>
              </Avatar>
            </>
          )}
          <Button asChild variant="ghost">
            <Link to="/settings">Settings</Link>
          </Button>
          <LogOutDialog />
        </div>
      </header>
      <VerifyEmailBanner />
      <Outlet />
    </div>
  )
}
