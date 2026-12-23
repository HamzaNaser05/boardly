// The frame around every page for a logged-in user: a header with the logo (a link to the
// boards), who is logged in, links to the admin pages (if the user may open them) and Settings,
// and the "Log out" button. Below it, the banner for unverified users.
import { SettingsIcon, ShieldIcon } from 'lucide-react'
import { Link, Outlet } from 'react-router'

import { BrandMark } from '@/components/BrandMark'
import { Button } from '@/components/ui/button'
import { UserAvatar } from '@/components/UserAvatar'
import { LogOutDialog } from '@/features/auth/LogOutDialog'
import { adminPagesFor } from '@/features/admin/admin-pages'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import { VerifyEmailBanner } from '@/features/auth/VerifyEmailBanner'

export function AppLayout() {
  const { data: user } = useCurrentUser()

  return (
    // A column as tall as the window, so the board page can fill the space that is left.
    <div className="flex min-h-screen flex-col">
      {/* On a phone there is little room: less space, and the logo, Admin and Settings show
          without their words. Screen readers still read them (sr-only). */}
      <header className="flex flex-wrap items-center justify-between gap-y-2 border-b bg-card px-4 py-3 sm:px-6">
        <Link
          to="/boards"
          className="flex items-center gap-2 rounded-md text-lg font-bold outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <BrandMark className="size-8 text-lg" />
          <span className="sr-only sm:not-sr-only">Boardly</span>
        </Link>
        <div className="flex items-center gap-1 sm:gap-3">
          {user && (
            <>
              <span className="hidden text-sm md:inline">
                {user.display_name}
              </span>
              <UserAvatar name={user.display_name} />
            </>
          )}
          {user && adminPagesFor(user.permissions).length > 0 && (
            <Button asChild variant="ghost">
              <Link to="/admin" title="Admin">
                <ShieldIcon aria-hidden />
                <span className="sr-only sm:not-sr-only">Admin</span>
              </Link>
            </Button>
          )}
          <Button asChild variant="ghost">
            <Link to="/settings" title="Settings">
              <SettingsIcon aria-hidden />
              <span className="sr-only sm:not-sr-only">Settings</span>
            </Link>
          </Button>
          <LogOutDialog />
        </div>
      </header>
      <VerifyEmailBanner />
      <Outlet />
    </div>
  )
}
