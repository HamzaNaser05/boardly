// The frame of the admin pages: a menu to go from one to the other, above the page.
import { Navigate, NavLink, Outlet } from 'react-router'

import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import { cn } from '@/lib/utils'

import { ADMIN_PAGES, adminPagesFor } from './admin-pages'

export function AdminLayout() {
  const { data: user } = useCurrentUser()
  const pages = user ? adminPagesFor(user.permissions) : []

  return (
    <>
      {pages.length > 0 && (
        <nav
          aria-label="Admin pages"
          className="mx-auto w-full max-w-4xl px-6 pt-6"
        >
          <ul className="flex gap-4 border-b sm:gap-6">
            {pages.map((page) => (
              <li key={page.path}>
                {/* NavLink also tells screen readers which page is open (aria-current). */}
                <NavLink
                  to={page.path}
                  className={({ isActive }) =>
                    cn(
                      '-mb-px flex items-center gap-2 whitespace-nowrap rounded-t-md border-b-2 px-1 py-2 font-semibold outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
                      isActive
                        ? 'border-primary text-foreground'
                        : 'border-transparent text-muted-foreground hover:text-foreground',
                    )
                  }
                >
                  <page.Icon aria-hidden className="size-4" />
                  {page.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      )}
      <Outlet />
    </>
  )
}

// The address /admin: goes to the first page that the user may open.
export function AdminHome() {
  const { data: user, isPending } = useCurrentUser()
  if (isPending) return <LoadingPlaceholder>{null}</LoadingPlaceholder>

  // Without any admin page (or without the user), the first page says what is wrong.
  const [page = ADMIN_PAGES[0]] = adminPagesFor(user?.permissions ?? [])
  return <Navigate to={page.path} replace />
}
