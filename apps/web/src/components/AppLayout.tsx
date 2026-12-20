// The frame around every page for a logged-in user: a header with who is logged in and the
// "Log out" button. A temporary version: the real navigation comes with the dashboard (M3).
import { Outlet } from 'react-router'

import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { LogOutDialog } from '@/features/auth/LogOutDialog'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import { getInitials } from '@/lib/initials'

export function AppLayout() {
  const { data: user } = useCurrentUser()

  return (
    <div className="min-h-screen">
      <header className="flex items-center justify-between border-b bg-card px-6 py-3">
        <span className="text-lg font-bold">Boardly</span>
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
          <LogOutDialog />
        </div>
      </header>
      <Outlet />
    </div>
  )
}
